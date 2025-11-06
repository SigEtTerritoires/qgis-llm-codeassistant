import json
import os
import re
import requests
from qgis.PyQt.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QLineEdit, QPushButton, QTextEdit,
    QLabel, QMessageBox, QAction, QHBoxLayout, QFileDialog, QDialog,
    QFormLayout, QDialogButtonBox, QPlainTextEdit, QApplication
)
from qgis.PyQt.QtCore import Qt, QThread, pyqtSignal
from qgis.PyQt.QtGui import QFont, QClipboard, QTextOption
from PyQt5.QtGui import QTextCursor, QTextCharFormat, QColor
import re, ast, traceback
from qgis.core import QgsProject, QgsExpression, QgsRasterLayer, QgsVectorLayer

# ---------- SETTINGS FILE ----------
def get_config_path():
    plugin_dir = os.path.dirname(__file__)
    return os.path.join(plugin_dir, "config.json")

def load_config():
    path = get_config_path()
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {"server_url": "http://127.0.0.1:5000"}

def save_config(cfg):
    with open(get_config_path(), "w") as f:
        json.dump(cfg, f, indent=2)

# ---------- THREAD ----------
class LlmRequestThread(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, payload, server_url):
        super().__init__()
        self.payload = payload
        self.server_url = server_url

    def run(self):
        try:
            response = requests.post(
                f"{self.server_url}/analyze",
                json=self.payload,
                timeout=240
            )
            if response.status_code == 200:
                data = response.json()
                # ⚡ Émettre le JSON complet
                self.finished.emit(json.dumps(data))
            else:
                self.error.emit(f"Server error: {response.text}")
        except Exception as e:
            self.error.emit(str(e))

# ---------- SETTINGS DIALOG ----------
class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("LLM Assistant - Settings")

        cfg = load_config()
        layout = QFormLayout(self)
        self.server_input = QLineEdit(cfg.get("server_url", "http://127.0.0.1:5000"))
        layout.addRow("Server URL:", self.server_input)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(btns)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)

    def get_values(self):
        return {"server_url": self.server_input.text().strip()}

# ---------- MAIN PLUGIN ----------
class QgisLlmAssistant:
    def __init__(self, iface):
        self.iface = iface
        self.dock = None
        self.action = None
        self.settings_action = None
        self.config = load_config()

    def initGui(self):
        self.action = QAction("LLM Assistant", self.iface.mainWindow())
        self.action.triggered.connect(self.open_dock)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&LLM Assistant", self.action)

        self.settings_action = QAction("Settings", self.iface.mainWindow())
        self.settings_action.triggered.connect(self.open_settings)
        self.iface.addPluginToMenu("&LLM Assistant", self.settings_action)

    def unload(self):
        self.iface.removePluginMenu("&LLM Assistant", self.action)
        self.iface.removePluginMenu("&LLM Assistant", self.settings_action)
        self.iface.removeToolBarIcon(self.action)
        if self.dock:
            self.iface.removeDockWidget(self.dock)

    def open_settings(self):
        dlg = SettingsDialog()
        if dlg.exec_():
            self.config.update(dlg.get_values())
            save_config(self.config)
            QMessageBox.information(None, "Saved", "Settings saved successfully.")

    def open_dock(self):
        if self.dock:
            self.dock.show()
            return

        self.dock = QDockWidget("QGIS LLM Assistant", self.iface.mainWindow())
        self.dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)

        widget = QWidget()
        layout = QVBoxLayout()

        self.prompt_input = QLineEdit()
        self.prompt_input.setPlaceholderText("Ask your question about the current QGIS project...")
        layout.addWidget(self.prompt_input)

        btn_layout = QHBoxLayout()
        self.send_btn = QPushButton("Send")
        btn_layout.addWidget(self.send_btn)
        self.status_label = QLabel("")
        btn_layout.addWidget(self.status_label)
        layout.addLayout(btn_layout)

        self.output_box = QTextEdit()
        self.output_box.setReadOnly(True)
        self.output_box.setFont(QFont("Consolas", 10))
        layout.addWidget(QLabel("🧠 Assistant Response:"))
        layout.addWidget(self.output_box)
        
        layout.addWidget(QLabel("💡 Suggested PyQGIS Code:"))
        self.code_box = QPlainTextEdit()
        self.code_box.setFont(QFont("Consolas", 10))
        self.code_box.setContextMenuPolicy(Qt.DefaultContextMenu)
        self.code_box.setReadOnly(False)
        self.code_box.setWordWrapMode(QTextOption.NoWrap)  # ✅ compatible QPlainTextEdit
        self.code_box.setPlaceholderText("Code suggestions will appear here if any.")
        layout.addWidget(self.code_box)
        copy_btn = QPushButton("📋 Copy Code")
        copy_btn.clicked.connect(self.copy_code)
        layout.addWidget(copy_btn)

        run_btn = QPushButton("▶ Run Code")
        run_btn.clicked.connect(self.run_code_auto_fix)
        layout.addWidget(run_btn)

        widget.setLayout(layout)
        self.dock.setWidget(widget)
        self.iface.addDockWidget(Qt.RightDockWidgetArea, self.dock)

        self.send_btn.clicked.connect(self.send_prompt)
        # --- NEW UTILITY BUTTONS ---
        util_layout = QHBoxLayout()

        copy_clean_btn = QPushButton("📋 Copy Clean Code")
        copy_clean_btn.clicked.connect(self.copy_clean_code)
        util_layout.addWidget(copy_clean_btn)

        export_btn = QPushButton("💾 Export .py")
        export_btn.clicked.connect(self.export_clean_code)
        util_layout.addWidget(export_btn)

        run_step_btn = QPushButton("⚙️ Run Step-by-Step")
        run_step_btn.clicked.connect(self.run_code_step_by_step)
        util_layout.addWidget(run_step_btn)

        layout.addLayout(util_layout)

    def get_layer_info(self):
        layers = QgsProject.instance().mapLayers().values()
        info = []
        for layer in layers:
            if layer.type() == layer.VectorLayer:
                info.append(
                    f"Vector layer: {layer.name()} "
                    f"({layer.featureCount()} features, {len(layer.fields())} fields, CRS={layer.crs().authid()})"
                )
            elif layer.type() == layer.RasterLayer:
                info.append(
                    f"Raster layer: {layer.name()} "
                    f"({layer.bandCount()} bands, CRS={layer.crs().authid()})"
                )
        return "\n".join(info) if info else "(no layers loaded)"

    def send_prompt(self):
        question = self.prompt_input.text().strip()
        if not question:
            QMessageBox.warning(None, "Warning", "Please enter a question.")
            return

        self.output_box.clear()
        self.code_box.clear()
        self.status_label.setText("🧠 Thinking...")

        layer_info = self.get_layer_info()
        payload = {"prompt": f"The current QGIS project contains:\n{layer_info}\n\nQuestion: {question}"}

        self.thread = LlmRequestThread(payload, self.config.get("server_url", "http://127.0.0.1:5000"))
        self.thread.finished.connect(self.display_response)
        self.thread.error.connect(self.display_error)
        self.thread.start()

    def display_response(self, text):
        """
        Remplace la version précédente.
        Attend un texte JSON émis par LlmRequestThread (json.dumps(data)).
        Affiche métadonnées + réponse, place un code nettoyé dans code_box
        et surligne les lignes problématiques.
        """
        self.status_label.setText("✅ Done")
        import json

        try:
            data = json.loads(text)
            resp_text = data.get("response", "(no response)")
            model_used = data.get("model_used", "")
            cpu_avail = data.get("available_cpu_gb", "")
            gpu_avail = data.get("available_gpu_gb", "")
            elapsed = data.get("processing_time_s", "")

            # --- Affichage résumé assistant (métadonnées + response) ---
            full_text = (
                f"Model used: {model_used}\n"
                f"CPU available: {cpu_avail} GB\n"
                f"GPU available: {gpu_avail} GB\n"
                f"Processing time: {elapsed} s\n\n"
                f"Response:\n{resp_text}"
            )
            self.output_box.setPlainText(full_text)

            # --- EXTRACTION DU CODE EXÉCUTABLE ---
            # 1) Blocs Markdown ```python ... ```
            code_blocks = re.findall(r"```(?:python)?\n([\s\S]+?)```", resp_text)
            if code_blocks:
                final_code = "\n\n".join([cb.strip() for cb in code_blocks])
            else:
                # 2) fallback : extraire lignes ressemblant à du code (filtre simple)
                lines = resp_text.splitlines()
                code_lines = []
                for line in lines:
                    stripped = line.strip()
                    # ignorer les lignes de métadonnées ou explications
                    if not stripped:
                        continue
                    if any(stripped.startswith(p) for p in (
                        "Model used", "CPU available", "GPU available", "Processing time", "Response:"
                    )):
                        continue
                    # garder la ligne si elle contient des caractères de code usuels
                    if (("(" in stripped and ")" in stripped) or
                        "=" in stripped or
                        stripped.startswith(("import ", "from ", "def ", "class ", "if ", "for ", "while ", "try ", "@")) or
                        stripped.endswith(":")):
                        code_lines.append(line)
                    else:
                        # garder les lignes qui semblent être des appels qgis.* ou Qgs*
                        if re.search(r"\b(qgis|Qgs)\w+", stripped):
                            code_lines.append(line)
                final_code = "\n".join(code_lines)

            # 3) Nettoyages simples / normalisation
            # Normaliser chemins Windows (préparer pour exec)
            final_code = final_code.replace("\\", "\\\\")
            # Corriger erreurs fréquentes de LLM (exemples)
            final_code = final_code.replace("load_ coral_data()", "load_coral_data()")
            final_code = re.sub(r"from qgis\.extensions import coral", "# ⚠️ import coral skipped (non standard)", final_code)

            # Placer le code dans code_box (même s'il est vide)
            self.code_box.setPlainText(final_code)

            # --- SURBRILLANCE LIGNE PAR LIGNE ---
            cursor = self.code_box.textCursor()
            # formats
            fmt_warn = QTextCharFormat()
            fmt_warn.setBackground(QColor("yellow"))
            fmt_block = QTextCharFormat()
            fmt_block.setBackground(QColor("red"))
            fmt_block.setForeground(QColor("white"))

            # pour chaque ligne, tester la syntaxe et détecter motifs à risque
            problem_patterns = [
                r"^\s*from .* import .*$",        # imports (potentiellement non standard)
                r".*load_.*\(",                   # fonctions mal nommées
                r".*\.save\(",                    # opérations de sauvegarde
                r".*qgis\..*",                    # appels qgis non standard
            ]

            for line_num, line in enumerate(final_code.splitlines(), start=1):
                stripped = line.strip()
                # si ligne vide -> skip
                if not stripped:
                    continue

                # 1) test rapide de syntaxe (compile)
                try:
                    # On compile la ligne seule ; les expressions partielles lèveront une exception
                    compile(stripped, "<string>", "exec")
                    syntax_ok = True
                except Exception:
                    syntax_ok = False

                # si syntaxe KO -> rouge (bloquante)
                if not syntax_ok:
                    cursor.movePosition(QTextCursor.Start)
                    cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, line_num - 1)
                    cursor.select(QTextCursor.LineUnderCursor)
                    cursor.setCharFormat(fmt_block)
                    continue

                # 2) sinon, vérifier motifs suspects -> jaune
                suspicious = False
                for pattern in problem_patterns:
                    if re.match(pattern, stripped):
                        suspicious = True
                        break
                if suspicious:
                    cursor.movePosition(QTextCursor.Start)
                    cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, line_num - 1)
                    cursor.select(QTextCursor.LineUnderCursor)
                    cursor.setCharFormat(fmt_warn)

        except Exception:
            # Si JSON mal formé ou autre erreur -> afficher texte brut
            self.output_box.setPlainText(text)
            self.code_box.setPlainText(text)


    def display_error(self, err):
        self.status_label.setText("❌ Error")
        self.output_box.setPlainText(f"Error: {err}")

    def copy_code(self):
        code = self.code_box.toPlainText().strip()
        if code:
            clipboard = QApplication.clipboard()
            clipboard.setText(code)
            QMessageBox.information(None, "Copied", "PyQGIS code copied to clipboard.")
        else:
            QMessageBox.warning(None, "No code", "No code to copy.")

    def run_code_auto_fix(self):
        """
        Exécute le code PyQGIS généré automatiquement avec :
        ✅ corrections intelligentes (imports manquants, fonctions obsolètes, alias qgis.*)
        ✅ exécution par blocs pour éviter les erreurs globales
        ✅ surlignage ligne par ligne (succès / corrigée / bloquée)
        """

        import ast, re, traceback
        from qgis.core import QgsProject, QgsExpression, QgsRasterLayer, QgsVectorLayer

        # Import conditionnel de QgsRasterCalculator selon version
        try:
            from qgis.analysis import QgsRasterCalculator, QgsRasterCalculatorEntry
        except ImportError:
            try:
                from qgis.core import QgsRasterCalculator, QgsRasterCalculatorEntry
            except ImportError:
                QgsRasterCalculator = None
                QgsRasterCalculatorEntry = None

        raw_code = self.code_box.toPlainText().strip()
        if not raw_code:
            self.output_box.append("⚠️ No code to execute.")
            return

        code_lines = list(dict.fromkeys(raw_code.splitlines()))
        max_attempts = 5
        applied_corrections = set()
        line_status = ["pending"] * len(code_lines)

        self.output_box.append("▶ Starting code execution with auto-fix...\n")

        for attempt in range(max_attempts):
            code_text = "\n".join(code_lines)

            # Nettoyer imports ou classes obsolètes avant exécution
            code_text = re.sub(
                r"from qgis\.core import .*QgsMapLayerRegistry.*",
                "# ⚠️ Removed deprecated QgsMapLayerRegistry import",
                code_text
            )

            # Vérification syntaxique
            try:
                ast.parse(code_text)
            except SyntaxError as e:
                self.output_box.append(f"⚠️ Syntax error line {e.lineno}: {e.msg}")
                if e.lineno and e.lineno - 1 < len(line_status):
                    line_status[e.lineno - 1] = "blocked"
                continue

            local_ctx = {
                "iface": self.iface,
                "QgsProject": QgsProject,
                "QgsExpression": QgsExpression,
                "QgsVectorLayer": QgsVectorLayer,
                "QgsRasterLayer": QgsRasterLayer,
                "QgsRasterCalculator": QgsRasterCalculator,
                "QgsRasterCalculatorEntry": QgsRasterCalculatorEntry,
            }

            try:
                exec(code_text, {}, local_ctx)
                success = True
                for i in range(len(code_lines)):
                    if line_status[i] == "pending":
                        line_status[i] = "success"
                break

            except Exception as e:
                err_msg = str(e)
                success = False
                modified = False

                # --- Corrections automatiques principales ---
                if "qgis.open_raster" in code_text and "qgis.open_raster" not in applied_corrections:
                    code_text = re.sub(
                        r"qgis\.open_raster\((.*?)\)",
                        (
                            "layers = QgsProject.instance().mapLayersByName(\\1)\n"
                            "if layers:\n"
                            "    raster_layer = layers[0]\n"
                            "    if not isinstance(raster_layer, QgsRasterLayer):\n"
                            "        raise Exception(f\"Layer {\\1} is not a raster\")\n"
                            "else:\n"
                            "    raster_layer = QgsRasterLayer(\\1, 'RasterLayer')\n"
                            "    if not raster_layer.isValid():\n"
                            "        raise Exception(f\"Raster layer {\\1} is invalid\")\n"
                            "    QgsProject.instance().addMapLayer(raster_layer)"
                        ),
                        code_text
                    )
                    applied_corrections.add("qgis.open_raster → QgsRasterLayer")
                    modified = True

                elif "qgis.open_vector" in code_text and "qgis.open_vector" not in applied_corrections:
                    code_text = re.sub(
                        r"qgis\.open_vector\((.*?)\)",
                        (
                            "layers = QgsProject.instance().mapLayersByName(\\1)\n"
                            "if layers:\n"
                            "    vector_layer = layers[0]\n"
                            "    if not isinstance(vector_layer, QgsVectorLayer):\n"
                            "        raise Exception(f\"Layer {\\1} is not a vector\")\n"
                            "else:\n"
                            "    vector_layer = QgsVectorLayer(\\1, 'VectorLayer', 'ogr')\n"
                            "    if not vector_layer.isValid():\n"
                            "        raise Exception(f\"Vector layer {\\1} is invalid\")\n"
                            "    QgsProject.instance().addMapLayer(vector_layer)"
                        ),
                        code_text
                    )
                    applied_corrections.add("qgis.open_vector → QgsVectorLayer")
                    modified = True

                elif "QgsMapLayerRegistry" in err_msg:
                    code_text = re.sub(r".*QgsMapLayerRegistry.*", "# ⚠️ Removed QgsMapLayerRegistry reference", code_text)
                    applied_corrections.add("Removed QgsMapLayerRegistry reference")
                    modified = True

                elif "'QgsRasterLayer' object has no attribute 'raster'" in err_msg:
                    code_text = re.sub(r"\.raster", "", code_text)
                    applied_corrections.add("Removed invalid .raster attribute")
                    modified = True

                elif "iface.activeProject" in err_msg:
                    code_text = re.sub(r"iface\.activeProject\(\)", "QgsProject.instance()", code_text)
                    applied_corrections.add("iface.activeProject → QgsProject.instance()")
                    modified = True

                elif "evaluateExpression" in err_msg:
                    code_text = re.sub(
                        r"(\w+)\.dataProvider\(\)\.evaluateExpression\((.*?)\)",
                        r"# ⚠️ evaluateExpression() replaced by sample()\n\1.sample(QgsPointXY(0, 0), 1)",
                        code_text
                    )
                    applied_corrections.add("evaluateExpression → sample()")
                    modified = True

                # Si modifié → relancer
                if modified:
                    code_lines = code_text.splitlines()
                    for i in range(len(code_lines)):
                        if line_status[i] == "pending":
                            line_status[i] = "corrected"
                else:
                    tb = traceback.format_exc().splitlines()
                    last_line = tb[-1] if tb else err_msg
                    self.output_box.append(f"❌ Execution error: {last_line}")
                    blocked_idx = max(0, len(code_lines) - 1)
                    line_status[blocked_idx] = "blocked"
                    break

        # --- Surlignage visuel ---
        cursor = self.code_box.textCursor()
        self.code_box.setPlainText("\n".join(code_lines))

        fmt_success = QTextCharFormat()
        fmt_success.setBackground(QColor("#ccffcc"))  # vert clair
        fmt_corrected = QTextCharFormat()
        fmt_corrected.setBackground(QColor("yellow"))
        fmt_blocked = QTextCharFormat()
        fmt_blocked.setBackground(QColor("red"))
        fmt_blocked.setForeground(QColor("white"))

        cursor.movePosition(QTextCursor.Start)
        for idx, line in enumerate(code_lines):
            cursor.movePosition(QTextCursor.Start)
            cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, idx)
            cursor.select(QTextCursor.LineUnderCursor)
            if line_status[idx] == "success":
                cursor.setCharFormat(fmt_success)
            elif line_status[idx] == "corrected":
                cursor.setCharFormat(fmt_corrected)
            elif line_status[idx] == "blocked":
                cursor.setCharFormat(fmt_blocked)

        # --- Résumé final ---
        self.output_box.append("\n✅ Execution finished with highlights.")
        counts = {
            "success": line_status.count("success"),
            "corrected": line_status.count("corrected"),
            "blocked": line_status.count("blocked")
        }
        self.output_box.append(f"Lines executed successfully: {counts['success']}")
        self.output_box.append(f"Lines auto-corrected: {counts['corrected']}")
        self.output_box.append(f"Lines blocked: {counts['blocked']}")
        if applied_corrections:
            self.output_box.append("\n🛠️ Corrections applied:")
            for c in applied_corrections:
                self.output_box.append(f" • {c}")



    def highlight_corrected_lines(self, code, corrections):
        """
        Surbrillance des lignes contenant des corrections automatiques.
        """
        self.code_box.setPlainText(code)
        cursor = self.code_box.textCursor()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("yellow"))

        lines = code.splitlines()
        for line_num, line in enumerate(lines, start=1):
            for correction in corrections:
                if correction in line:
                    cursor.movePosition(QTextCursor.Start)
                    cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, line_num - 1)
                    cursor.select(QTextCursor.LineUnderCursor)
                    cursor.setCharFormat(fmt)
                    break
    def get_clean_code(self):
        """
        Retourne le code nettoyé sans commentaires, lignes vides ni surbrillance.
        """
        code = self.code_box.toPlainText().strip()
        if not code:
            QMessageBox.warning(None, "No code", "No code available.")
            return ""
        # Supprimer lignes de commentaires et vides
        clean_lines = [
            l for l in code.splitlines()
            if l.strip() and not l.strip().startswith("#")
        ]
        return "\n".join(clean_lines)

    def copy_clean_code(self):
        """
        Copie le code nettoyé dans le presse-papiers.
        """
        clean_code = self.get_clean_code()
        if not clean_code:
            return
        QApplication.clipboard().setText(clean_code)
        QMessageBox.information(None, "Copied", "Clean code copied to clipboard.")

    def export_clean_code(self):
        """
        Exporte le code nettoyé dans un fichier .py
        """
        clean_code = self.get_clean_code()
        if not clean_code:
            return

        path, _ = QFileDialog.getSaveFileName(None, "Export Python File", "", "Python Files (*.py)")
        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(clean_code)
            QMessageBox.information(None, "Exported", f"Code saved to:\n{path}")
        except Exception as e:
            QMessageBox.critical(None, "Error", f"Failed to save file:\n{e}")

    def run_code_step_by_step(self):
        """
        Exécute le code ligne par ligne avec retour visuel :
        🟩 = ligne exécutée avec succès
        🟥 = ligne en erreur (arrêt à cette ligne)
        ⏸️ = pause de 0.5 s entre chaque ligne pour un effet d’animation
        """
        import traceback
        import time
        from qgis.core import QgsProject, QgsExpression, QgsRasterLayer, QgsVectorLayer
        from PyQt5.QtGui import QTextCursor, QTextCharFormat, QColor
        from PyQt5.QtWidgets import QApplication

        code = self.get_clean_code()
        if not code:
            return

        lines = code.splitlines()
        local_ctx = {
            "iface": self.iface,
            "QgsProject": QgsProject,
            "QgsExpression": QgsExpression,
            "QgsVectorLayer": QgsVectorLayer,
            "QgsRasterLayer": QgsRasterLayer,
        }

        self.output_box.append("\n🔍 Starting step-by-step execution...\n")
        self.code_box.setPlainText(code)

        # Préparer le curseur et les styles
        cursor = self.code_box.textCursor()
        fmt_ok = QTextCharFormat()
        fmt_ok.setBackground(QColor(0, 255, 0, 60))  # vert clair
        fmt_err = QTextCharFormat()
        fmt_err.setBackground(QColor(255, 0, 0, 80))  # rouge clair

        for i, line in enumerate(lines, start=1):
            if not line.strip():
                continue  # ignore les lignes vides
            try:
                exec(line, {}, local_ctx)
                self.output_box.append(f"✅ Line {i}: OK → {line}")

                # Surligner la ligne exécutée en vert
                cursor.movePosition(QTextCursor.Start)
                cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, i - 1)
                cursor.select(QTextCursor.LineUnderCursor)
                cursor.setCharFormat(fmt_ok)

                QApplication.processEvents()
                time.sleep(0.5)  # ⏸️ pause pour animation

            except Exception as e:
                tb = traceback.format_exc(limit=1)
                self.output_box.append(f"❌ Line {i} error: {e}\n  ↳ {line}\n{tb}")

                # Surligner la ligne fautive en rouge
                cursor.movePosition(QTextCursor.Start)
                cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, i - 1)
                cursor.select(QTextCursor.LineUnderCursor)
                cursor.setCharFormat(fmt_err)

                QApplication.processEvents()
                break  # stop à la première erreur

        self.output_box.append("\n🧩 Step-by-step execution finished.")

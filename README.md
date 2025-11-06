# QGIS LLM Code Assistant

Un plugin expérimental pour QGIS permettant d’interagir avec un modèle de langage (LLM) local ou distant afin de générer, corriger et exécuter du code **PyQGIS** de manière interactive.

---

## 🚀 Objectif

Ce plugin explore l’intégration des modèles de langage (comme Gemma, Mistral, ou GPT) dans l’environnement QGIS pour :
- générer du code à partir de requêtes naturelles ;
- corriger automatiquement les erreurs fréquentes ;
- apprendre progressivement du contexte QGIS.

---

## 🧩 Installation

1. Cloner le dépôt ou télécharger le `.zip` :
 
   git clone https://github.com/SigEtTerritoires/qgis-llm-codeassistant.git


2. Copier le dossier dans :

   
   C:\Users\<nom>\AppData\Roaming\QGIS\QGIS3\profiles\default\python\plugins\
   

3. Activer le plugin dans QGIS :

   > Extensions → Installer/Gérer les extensions → QGIS LLM Code Assistant

---

## 🧠 Fonctionnement

* Le plugin communique avec un **serveur local** (`server.py`) basé sur `Flask`.
* Les requêtes sont traitées par un modèle LLM (ex : `gemma:2b`, `mistral`, `llama3`, etc.).
* Le code généré est exécuté progressivement dans QGIS avec un système **d’auto-fix intelligent** (import manquant, API obsolète, etc.).

---

## ⚗️ État du projet

Ce plugin est **expérimental et en évolution** :

* Les résultats varient selon le modèle utilisé.
* Certaines commandes PyQGIS nécessitent encore des corrections manuelles.
* Vos retours et suggestions sont bienvenus !

👉 Vous pouvez ouvrir une **issue** ou proposer une **pull request** sur GitHub.

---

## 🧑‍💻 Auteurs

Développé par **Atilio FRANCOIS**,
dans le cadre d’une expérimentation autour de l’IA appliquée à la géomatique open source.

---

## 📜 Licence

Ce projet est distribué sous licence **MIT**.



---



def classFactory(iface):
    from .qgis_llm_assistant import QgisLlmAssistant
    return QgisLlmAssistant(iface)

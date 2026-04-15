from backend.rag import search_codebase

def get_tools():
    return {
        "search_codebase": search_codebase
    }
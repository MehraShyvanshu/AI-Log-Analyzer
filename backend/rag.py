import os
import chromadb
from pathlib import Path
from backend.logger import logger

# Initialize ChromaDB client
try:
    chroma_client = chromadb.PersistentClient(path="backend/.chroma_db")
except:
    chroma_client = chromadb.Client()

COLLECTION_NAME = "project_codebase"
PROJECT_ROOT = Path(".")
EXCLUDED_DIRS = {'.git', '__pycache__', '.venv', 'node_modules', '.chroma_db', 'logs_archive'}
SUPPORTED_EXTENSIONS = {'.py', '.js', '.ts', '.html', '.css', '.json', '.md', '.txt', '.yaml', '.yml'}

def get_or_create_collection():
    """Get or create the ChromaDB collection"""
    try:
        collection = chroma_client.get_collection(name=COLLECTION_NAME)
    except:
        collection = chroma_client.create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )
    return collection

def index_project():
    """Dynamically index the entire project codebase"""
    collection = get_or_create_collection()
    
    logger.info(" Starting project indexing...")
    
    indexed_count = 0
    skipped_count = 0
    
    try:
        for file_path in PROJECT_ROOT.rglob('*'):
            # Skip excluded directories and files
            if any(excluded in file_path.parts for excluded in EXCLUDED_DIRS):
                continue
            
            if not file_path.is_file():
                continue
            
            # Only index supported file types
            if file_path.suffix not in SUPPORTED_EXTENSIONS:
                skipped_count += 1
                continue
            
            try:
                # Read file content
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                if not content.strip():
                    skipped_count += 1
                    continue
                
                # Generate unique ID for the file
                file_id = f"{str(file_path).replace(os.sep, '/')}"
                
                # Create metadata
                metadata = {
                    "file_path": str(file_path),
                    "file_name": file_path.name,
                    "extension": file_path.suffix,
                    "size": len(content)
                }
                
                # Check if document already exists
                existing = collection.get(ids=[file_id])
                
                if not existing['ids']:
                    # Add new document
                    collection.add(
                        ids=[file_id],
                        documents=[content[:5000]],  # Store first 5000 chars for context
                        metadatas=[metadata]
                    )
                    indexed_count += 1
                    
                    if indexed_count % 10 == 0:
                        logger.info(f"Indexed {indexed_count} files...")
            
            except Exception as e:
                logger.warning(f"Failed to index {file_path}: {str(e)}")
                skipped_count += 1
                continue
        
        logger.info(f"✅ Project indexing complete - {indexed_count} files indexed, {skipped_count} skipped")
        return indexed_count
    
    except Exception as e:
        logger.error(f"❌ Project indexing failed: {str(e)}")
        return 0

def search_codebase(query: str, results_count: int = 5):
    """Search the codebase using semantic search"""
    try:
        collection = get_or_create_collection()
        
        # Perform similarity search
        results = collection.query(
            query_texts=[query],
            n_results=results_count
        )
        
        if not results['ids'] or not results['ids'][0]:
            return {
                "status": "no_results",
                "query": query,
                "message": "No matching files found in codebase"
            }
        
        # Format results
        search_results = []
        for i, (doc_id, document, metadata, distance) in enumerate(zip(
            results['ids'][0],
            results['documents'][0],
            results['metadatas'][0],
            results['distances'][0] if 'distances' in results else []
        )):
            search_results.append({
                "rank": i + 1,
                "file_path": metadata.get('file_path', 'Unknown'),
                "file_name": metadata.get('file_name', 'Unknown'),
                "extension": metadata.get('extension', ''),
                "relevance_score": 1 - distance if distance else 0.9,
                "preview": document[:500] if document else "No preview available"
            })
        
        return {
            "status": "success",
            "query": query,
            "results": search_results,
            "total_results": len(search_results)
        }
    
    except Exception as e:
        logger.error(f"Search failed: {str(e)}")
        return {
            "status": "error",
            "query": query,
            "message": f"Search failed: {str(e)}"
        }

def analyze_error(error_message: str, stack_trace: str = None):
    """Analyze an error and find relevant code"""
    try:
        # Search for relevant code based on error message
        search_query = f"{error_message} {stack_trace if stack_trace else ''}"
        results = search_codebase(search_query, results_count=3)
        
        return {
            "error": error_message,
            "related_files": results.get("results", []),
            "analysis_timestamp": None
        }
    
    except Exception as e:
        logger.error(f"Error analysis failed: {str(e)}")
        return {
            "error": error_message,
            "status": "failed",
            "message": str(e)
        }

import threading

# Initialize indexing on startup in the background
def run_indexing_bg():
    try:
        index_project()
    except Exception as e:
        logger.warning(f"Failed to initialize project indexing: {str(e)}")

threading.Thread(target=run_indexing_bg, daemon=True).start()

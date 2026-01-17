from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from typing import Dict, Any, Optional
from ..auth import get_current_user
from ..language_framework_detection import LanguageFrameworkDetector
from ..architecture_summary import ArchitectureSummarizer
from ..dependency_mapping import DependencyMapper
from ..entry_point_detection import EntryPointDetector

router = APIRouter()

detector = LanguageFrameworkDetector()

@router.post("/repositories/{repo_id}/analyze")
async def analyze_repository_languages_frameworks(
    repo_id: str,
    background_tasks: BackgroundTasks,
    repo_path: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Analyze repository for languages and frameworks."""
    try:
        if not repo_path:
            # Try to find repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"

        # Run analysis in background
        background_tasks.add_task(detector.detect_languages_and_frameworks, repo_path, repo_id)

        return {
            "status": "analysis_started",
            "repo_id": repo_id,
            "repo_path": repo_path,
            "message": "Language and framework analysis started in background"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@router.get("/repositories/{repo_id}/languages")
async def get_repository_languages(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get detected languages for a repository."""
    try:
        from ..database import db_manager
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index and repo_index.languages:
            return {
                "repo_id": repo_id,
                "languages": repo_index.languages,
                "last_updated": repo_index.updated_at.isoformat() if repo_index.updated_at else None
            }
        else:
            return {
                "repo_id": repo_id,
                "languages": [],
                "message": "No language detection results found. Run analysis first."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get languages: {str(e)}")

@router.get("/repositories/{repo_id}/frameworks")
async def get_repository_frameworks(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get detected frameworks for a repository."""
    try:
        from ..database import db_manager
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index and repo_index.frameworks:
            return {
                "repo_id": repo_id,
                "frameworks": repo_index.frameworks,
                "last_updated": repo_index.updated_at.isoformat() if repo_index.updated_at else None
            }
        else:
            return {
                "repo_id": repo_id,
                "frameworks": [],
                "message": "No framework detection results found. Run analysis first."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get frameworks: {str(e)}")

@router.get("/languages/supported")
async def get_supported_languages():
    """Get list of supported programming languages for detection."""
    return {
        "languages": [
            "python", "javascript", "typescript", "java", "csharp", "cpp", "c", "go", "rust",
            "php", "ruby", "scala", "kotlin", "swift", "dart", "r", "julia", "haskell",
            "ocaml", "fsharp", "yaml", "json", "xml", "sql", "shell", "dockerfile",
            "makefile", "html", "css"
        ],
        "total_supported": 28
    }

@router.get("/frameworks/supported")
async def get_supported_frameworks():
    """Get list of supported frameworks for detection."""
    return {
        "frameworks": [
            # Python
            "django", "flask", "fastapi",
            # JavaScript/TypeScript
            "react", "vue", "angular", "express", "nextjs",
            # Java
            "spring",
            # .NET
            "asp.net",
            # Go
            "gin",
            # PHP
            "laravel",
            # Ruby
            "rails",
            # Infrastructure
            "terraform", "kubernetes", "docker"
        ],
        "categories": {
            "web": ["django", "flask", "fastapi", "express", "laravel", "rails", "spring", "asp.net", "gin"],
            "frontend": ["react", "vue", "angular", "nextjs"],
            "infrastructure": ["terraform", "kubernetes", "docker"],
            "library": []  # Others
        }
    }

# Architecture summary endpoints
summarizer = ArchitectureSummarizer()

@router.post("/repositories/{repo_id}/architecture/summary")
async def generate_architecture_summary(
    repo_id: str,
    detail_level: str = "comprehensive",
    repo_path: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Generate AI-powered architecture summary for a repository."""
    try:
        if not repo_path:
            # Try to find repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"

        if detail_level not in ["overview", "detailed", "comprehensive"]:
            raise HTTPException(status_code=400, detail="Invalid detail_level. Must be 'overview', 'detailed', or 'comprehensive'")

        summary = await summarizer.generate_architecture_summary(repo_path, repo_id, detail_level)

        return summary

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Architecture summary generation failed: {str(e)}")

@router.get("/repositories/{repo_id}/architecture/summary")
async def get_architecture_summary(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get stored architecture summary for a repository."""
    try:
        summary = await summarizer.get_stored_summary(repo_id)

        if summary:
            return summary
        else:
            return {
                "repo_id": repo_id,
                "status": "not_found",
                "message": "No architecture summary found. Generate one first using POST endpoint."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get architecture summary: {str(e)}")

@router.get("/architecture/detail-levels")
async def get_detail_levels():
    """Get available detail levels for architecture summaries."""
    return {
        "detail_levels": {
            "overview": "High-level 2-3 sentence summary for stakeholders",
            "detailed": "Comprehensive technical description for developers",
            "comprehensive": "Complete analysis including technical deep-dive and recommendations"
        }
    }

# Dependency mapping endpoints
mapper = DependencyMapper()

@router.post("/repositories/{repo_id}/dependencies")
async def map_repository_dependencies(
    repo_id: str,
    repo_path: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Map dependencies for a repository."""
    try:
        if not repo_path:
            # Try to find repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"

        dependencies = await mapper.map_dependencies(repo_path, repo_id)

        return dependencies

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Dependency mapping failed: {str(e)}")

@router.get("/repositories/{repo_id}/dependencies")
async def get_repository_dependencies(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get dependency mapping for a repository."""
    try:
        from ..database import db_manager
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index and repo_index.dependencies:
            return {
                "repo_id": repo_id,
                "dependencies": repo_index.dependencies,
                "dependency_graph": repo_index.dependency_graph,
                "last_updated": repo_index.updated_at.isoformat() if repo_index.updated_at else None
            }
        else:
            return {
                "repo_id": repo_id,
                "dependencies": {},
                "message": "No dependency mapping results found. Run dependency mapping first."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dependencies: {str(e)}")

@router.get("/dependencies/types")
async def get_dependency_types():
    """Get supported dependency types."""
    return {
        "dependency_types": [
            "services",
            "databases",
            "apis",
            "message_queues",
            "external_services",
            "internal_modules"
        ],
        "descriptions": {
            "services": "Internal microservices or service components",
            "databases": "Database connections and ORMs",
            "apis": "API clients and HTTP communication libraries",
            "message_queues": "Message queue and event streaming systems",
            "external_services": "External service dependencies and integrations",
            "internal_modules": "Internal module and package dependencies"
        }
    }

# Entry point detection endpoints
entry_detector = EntryPointDetector()

@router.post("/repositories/{repo_id}/entry-points")
async def identify_entry_points_and_modules(
    repo_id: str,
    repo_path: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Identify entry points and key modules for a repository."""
    try:
        if not repo_path:
            # Try to find repository path (this would need proper path resolution in production)
            repo_path = f"/tmp/repos/{repo_id}"

        analysis = await entry_detector.identify_entry_points_and_key_modules(repo_path, repo_id)

        return analysis

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Entry point detection failed: {str(e)}")

@router.get("/repositories/{repo_id}/entry-points")
async def get_repository_entry_points(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get entry points for a repository."""
    try:
        from ..database import db_manager
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index and repo_index.entry_points:
            return {
                "repo_id": repo_id,
                "entry_points": repo_index.entry_points,
                "last_updated": repo_index.updated_at.isoformat() if repo_index.updated_at else None
            }
        else:
            return {
                "repo_id": repo_id,
                "entry_points": [],
                "message": "No entry point detection results found. Run entry point detection first."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get entry points: {str(e)}")

@router.get("/repositories/{repo_id}/key-modules")
async def get_repository_key_modules(
    repo_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Get key modules for a repository."""
    try:
        from ..database import db_manager
        repo_index = db_manager.get_repository_index(repo_id)

        if repo_index and repo_index.key_modules:
            return {
                "repo_id": repo_id,
                "key_modules": repo_index.key_modules,
                "last_updated": repo_index.updated_at.isoformat() if repo_index.updated_at else None
            }
        else:
            return {
                "repo_id": repo_id,
                "key_modules": [],
                "message": "No key module detection results found. Run entry point detection first."
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get key modules: {str(e)}")

@router.get("/entry-points/patterns")
async def get_entry_point_patterns():
    """Get supported entry point patterns by language."""
    return {
        "languages": ["python", "javascript", "typescript", "java", "csharp", "go", "rust", "php", "ruby"],
        "common_patterns": {
            "main_files": ["main.py", "app.py", "index.js", "Main.java", "Program.cs", "main.go"],
            "framework_files": {
                "django": ["manage.py", "wsgi.py"],
                "flask": ["app.py", "run.py"],
                "express": ["app.js", "server.js"],
                "spring": ["Application.java"],
                "asp.net": ["Program.cs", "Startup.cs"]
            }
        }
    }

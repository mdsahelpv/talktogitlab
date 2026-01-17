import os
import re
from typing import Dict, List, Any, Optional, Set, Tuple
from pathlib import Path
from collections import defaultdict, Counter

from .language_framework_detection import LanguageFrameworkDetector

class EntryPointDetector:
    """Identifies entry points and key modules in software projects."""

    def __init__(self):
        self.lang_detector = LanguageFrameworkDetector()
        self.entry_point_patterns = self._load_entry_point_patterns()
        self.module_importance_patterns = self._load_module_importance_patterns()

    def _load_entry_point_patterns(self) -> Dict[str, Any]:
        """Load patterns for identifying entry points by language and framework."""
        return {
            "python": {
                "files": [
                    "main.py", "__main__.py", "app.py", "application.py", "run.py",
                    "server.py", "manage.py", "wsgi.py", "asgi.py", "cli.py"
                ],
                "functions": [
                    "if __name__ == '__main__':", "main(", "run_app(", "create_app("
                ],
                "frameworks": {
                    "django": ["manage.py", "wsgi.py", "asgi.py"],
                    "flask": ["app.py", "application.py", "run.py"],
                    "fastapi": ["main.py", "app.py", "server.py"],
                    "tornado": ["server.py", "application.py"]
                }
            },
            "javascript": {
                "files": [
                    "index.js", "app.js", "server.js", "main.js", "start.js",
                    "bin/www", "www.js"
                ],
                "functions": [
                    "app.listen(", "server.listen(", "createServer("
                ],
                "frameworks": {
                    "express": ["app.js", "server.js", "index.js", "bin/www"],
                    "koa": ["app.js", "server.js", "index.js"],
                    "fastify": ["app.js", "server.js", "index.js"],
                    "nextjs": ["server.js", "index.js"]
                }
            },
            "typescript": {
                "files": [
                    "index.ts", "app.ts", "server.ts", "main.ts", "start.ts"
                ],
                "functions": [
                    "app.listen(", "server.listen(", "createServer("
                ],
                "frameworks": {
                    "express": ["app.ts", "server.ts", "index.ts"],
                    "nest": ["main.ts", "app.ts"],
                    "fastify": ["app.ts", "server.ts", "index.ts"]
                }
            },
            "java": {
                "files": ["Main.java", "Application.java", "App.java"],
                "functions": ["public static void main("],
                "frameworks": {
                    "spring": ["Application.java", "Main.java"],
                    "maven": ["App.java"]
                }
            },
            "csharp": {
                "files": ["Program.cs", "Startup.cs", "Main.cs"],
                "functions": ["static void Main(", "public static void Main("],
                "frameworks": {
                    "asp.net": ["Program.cs", "Startup.cs"],
                    "console": ["Program.cs"]
                }
            },
            "go": {
                "files": ["main.go", "cmd/main.go", "server.go"],
                "functions": ["func main("],
                "frameworks": {
                    "gin": ["main.go", "server.go"],
                    "echo": ["main.go", "server.go"]
                }
            },
            "rust": {
                "files": ["main.rs", "lib.rs"],
                "functions": ["fn main("],
                "frameworks": {
                    "actix": ["main.rs"],
                    "rocket": ["main.rs"]
                }
            },
            "php": {
                "files": ["index.php", "app.php", "public/index.php"],
                "functions": [],
                "frameworks": {
                    "laravel": ["artisan", "public/index.php"],
                    "symfony": ["app.php", "console"]
                }
            },
            "ruby": {
                "files": ["app.rb", "application.rb", "config.ru"],
                "functions": [],
                "frameworks": {
                    "rails": ["config.ru", "application.rb"],
                    "sinatra": ["app.rb"]
                }
            }
        }

    def _load_module_importance_patterns(self) -> Dict[str, Any]:
        """Load patterns for identifying key modules."""
        return {
            "architectural_patterns": {
                "controllers": ["controller", "handler", "route", "endpoint"],
                "models": ["model", "entity", "schema", "dto"],
                "services": ["service", "manager", "provider", "client"],
                "repositories": ["repository", "dao", "data", "store"],
                "middleware": ["middleware", "interceptor", "filter"],
                "utils": ["util", "helper", "common", "shared"],
                "config": ["config", "settings", "env", "constants"]
            },
            "importance_indicators": {
                "high_importance": [
                    "database", "auth", "security", "core", "main", "app",
                    "application", "server", "api", "web", "http"
                ],
                "medium_importance": [
                    "service", "controller", "model", "util", "helper",
                    "middleware", "repository", "client", "manager"
                ]
            }
        }

    async def identify_entry_points_and_key_modules(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """
        Identify entry points and key modules in a repository.

        Args:
            repo_path: Path to the repository
            repo_id: Repository identifier

        Returns:
            Dictionary containing entry points and key modules analysis
        """
        try:
            # Get language and framework information
            lang_info = await self.lang_detector.detect_languages_and_frameworks(repo_path, repo_id)

            # Identify entry points
            entry_points = await self._identify_entry_points(repo_path, lang_info)

            # Identify key modules
            key_modules = await self._identify_key_modules(repo_path, lang_info)

            # Analyze module relationships
            module_relationships = self._analyze_module_relationships(repo_path, lang_info)

            result = {
                "repo_id": repo_id,
                "repo_path": repo_path,
                "entry_points": entry_points,
                "key_modules": key_modules,
                "module_relationships": module_relationships,
                "summary": {
                    "total_entry_points": len(entry_points),
                    "total_key_modules": len(key_modules),
                    "primary_entry_point": entry_points[0]["file"] if entry_points else None,
                    "architectural_patterns": list(set([m.get("architectural_role", "unknown") for m in key_modules]))
                }
            }

            # Store in database
            db_manager.create_or_update_repository_index(
                repo_id=repo_id,
                entry_points={"data": entry_points, "summary": result["summary"]},
                key_modules=key_modules
            )

            return result

        except Exception as e:
            return {
                "repo_id": repo_id,
                "error": str(e),
                "entry_points": [],
                "key_modules": []
            }

    async def _identify_entry_points(self, repo_path: str, lang_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Identify application entry points."""
        entry_points = []
        path = Path(repo_path)

        if not path.exists():
            return entry_points

        # Get primary language
        primary_lang = None
        languages = lang_info.get("languages", {}).get("languages", [])
        if languages:
            primary_lang = languages[0].get("name")

        # Get frameworks
        frameworks = lang_info.get("frameworks", {}).get("frameworks", [])
        framework_names = [fw.get("name", "").lower() for fw in frameworks]

        if primary_lang and primary_lang in self.entry_point_patterns:
            patterns = self.entry_point_patterns[primary_lang]

            # Check for framework-specific entry points first
            framework_entry_points = []
            for fw in frameworks:
                fw_name = fw.get("name", "").lower()
                fw_language = fw.get("language", "")
                if fw_language == primary_lang and fw_name in patterns.get("frameworks", {}):
                    expected_files = patterns["frameworks"][fw_name]
                    for expected_file in expected_files:
                        matches = list(path.glob(f"**/{expected_file}"))
                        for match in matches:
                            framework_entry_points.append({
                                "file": str(match.relative_to(path)),
                                "type": "framework_entry_point",
                                "framework": fw_name,
                                "language": primary_lang,
                                "confidence": 0.95
                            })

            if framework_entry_points:
                entry_points.extend(framework_entry_points)

            # Check for general entry points
            for entry_file in patterns.get("files", []):
                matches = list(path.glob(f"**/{entry_file}"))
                for match in matches:
                    # Skip if already found as framework entry point
                    if not any(ep["file"] == str(match.relative_to(path)) for ep in entry_points):
                        entry_points.append({
                            "file": str(match.relative_to(path)),
                            "type": "standard_entry_point",
                            "language": primary_lang,
                            "confidence": 0.85
                        })

            # Check file contents for entry point functions
            function_patterns = patterns.get("functions", [])
            if function_patterns:
                await self._scan_for_entry_functions(path, primary_lang, function_patterns, entry_points)

        # Sort by confidence
        entry_points.sort(key=lambda x: x.get("confidence", 0), reverse=True)

        return entry_points

    async def _scan_for_entry_functions(self, repo_path: Path, language: str,
                                      function_patterns: List[str], entry_points: List[Dict[str, Any]]):
        """Scan files for entry point functions."""
        source_ext = self._get_source_extension(language)
        if not source_ext:
            return

        for source_file in repo_path.glob(f"**/*{source_ext}"):
            try:
                with open(source_file, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                for pattern in function_patterns:
                    if pattern in content:
                        entry_points.append({
                            "file": str(source_file.relative_to(repo_path)),
                            "type": "function_entry_point",
                            "function_pattern": pattern,
                            "language": language,
                            "confidence": 0.8
                        })
                        break  # Only add once per file

            except Exception as e:
                continue

    async def _identify_key_modules(self, repo_path: str, lang_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Identify key modules based on naming patterns and import relationships."""
        key_modules = []
        path = Path(repo_path)

        if not path.exists():
            return key_modules

        # Get primary language
        primary_lang = None
        languages = lang_info.get("languages", {}).get("languages", [])
        if languages:
            primary_lang = languages[0].get("name")

        if not primary_lang:
            return key_modules

        source_ext = self._get_source_extension(primary_lang)
        if not source_ext:
            return key_modules

        # Analyze all source files
        file_import_counts = defaultdict(int)
        architectural_roles = defaultdict(list)

        for source_file in path.glob(f"**/*{source_ext}"):
            try:
                file_name = source_file.stem.lower()  # filename without extension
                file_path_str = str(source_file.relative_to(path))

                # Check architectural patterns
                architectural_role = self._identify_architectural_role(file_name, file_path_str)
                if architectural_role:
                    architectural_roles[architectural_role].append(file_path_str)

                # Check importance indicators
                importance_score = self._calculate_importance_score(file_name, file_path_str)
                if importance_score > 0.5:
                    key_modules.append({
                        "file": file_path_str,
                        "module_name": file_name,
                        "architectural_role": architectural_role or "utility",
                        "importance_score": importance_score,
                        "language": primary_lang
                    })

            except Exception as e:
                continue

        # Add files with high architectural significance
        for role, files in architectural_roles.items():
            if len(files) <= 5:  # Limit to top files per category
                for file_path in files:
                    if not any(km["file"] == file_path for km in key_modules):
                        key_modules.append({
                            "file": file_path,
                            "module_name": Path(file_path).stem,
                            "architectural_role": role,
                            "importance_score": 0.7,
                            "language": primary_lang
                        })

        # Sort by importance score
        key_modules.sort(key=lambda x: x.get("importance_score", 0), reverse=True)

        return key_modules[:20]  # Limit to top 20 key modules

    def _identify_architectural_role(self, file_name: str, file_path: str) -> Optional[str]:
        """Identify the architectural role of a file based on naming patterns."""
        file_name_lower = file_name.lower()
        file_path_lower = file_path.lower()

        patterns = self.module_importance_patterns["architectural_patterns"]

        for role, indicators in patterns.items():
            if any(indicator in file_name_lower or indicator in file_path_lower for indicator in indicators):
                return role

        return None

    def _calculate_importance_score(self, file_name: str, file_path: str) -> float:
        """Calculate importance score for a module."""
        score = 0.0
        file_name_lower = file_name.lower()
        file_path_lower = file_path.lower()

        # Check high importance indicators
        high_indicators = self.module_importance_patterns["importance_indicators"]["high_importance"]
        for indicator in high_indicators:
            if indicator in file_name_lower or indicator in file_path_lower:
                score += 0.4

        # Check medium importance indicators
        medium_indicators = self.module_importance_patterns["importance_indicators"]["medium_importance"]
        for indicator in medium_indicators:
            if indicator in file_name_lower or indicator in file_path_lower:
                score += 0.2

        # File location bonuses
        if "core" in file_path_lower or "main" in file_path_lower:
            score += 0.2
        if "src" in file_path_lower or "app" in file_path_lower:
            score += 0.1

        return min(score, 1.0)

    def _analyze_module_relationships(self, repo_path: str, lang_info: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze relationships between modules."""
        relationships = {
            "import_graph": {},
            "central_modules": [],
            "isolated_modules": []
        }

        # This is a simplified implementation
        # In a full implementation, this would build an actual import graph
        # by parsing import statements across all files

        return relationships

    def _get_source_extension(self, language: str) -> Optional[str]:
        """Get the source file extension for a language."""
        extensions = {
            "python": ".py",
            "javascript": ".js",
            "typescript": ".ts",
            "java": ".java",
            "csharp": ".cs",
            "go": ".go",
            "rust": ".rs",
            "php": ".php",
            "ruby": ".rb"
        }
        return extensions.get(language.lower())

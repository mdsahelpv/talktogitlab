import os
import re
from typing import Dict, List, Any, Optional, Set
from pathlib import Path
import json

class ProjectClassifier:
    """Classifies software projects based on their structure and files."""

    def __init__(self):
        self.classification_patterns = self._load_classification_patterns()

    def _load_classification_patterns(self) -> Dict[str, Any]:
        """Load patterns for project classification."""
        return {
            "backend": {
                "languages": ["python", "java", "csharp", "go", "rust", "scala", "kotlin", "php"],
                "frameworks": {
                    "python": ["django", "flask", "fastapi", "tornado", "bottle"],
                    "java": ["spring", "hibernate", "maven", "gradle"],
                    "csharp": ["asp.net", "entity-framework", ".net-core"],
                    "go": ["gin", "echo", "fiber"],
                    "php": ["laravel", "symfony", "codeigniter"]
                },
                "indicators": [
                    "server", "api", "backend", "service", "microservice",
                    "database", "sql", "orm", "model", "controller"
                ],
                "config_files": [
                    "requirements.txt", "setup.py", "Pipfile", "poetry.lock",
                    "pom.xml", "build.gradle", "application.properties", "application.yml",
                    "appsettings.json", "web.config", "composer.json"
                ]
            },
            "frontend": {
                "languages": ["javascript", "typescript", "html", "css"],
                "frameworks": {
                    "javascript": ["react", "vue", "angular", "jquery", "backbone"],
                    "typescript": ["react", "vue", "angular", "ionic"]
                },
                "indicators": [
                    "client", "frontend", "ui", "ux", "component", "view",
                    "template", "style", "css", "js", "browser"
                ],
                "config_files": [
                    "package.json", "yarn.lock", "tsconfig.json", "webpack.config.js",
                    "babel.config.js", "vue.config.js", "angular.json", "next.config.js"
                ]
            },
            "infrastructure": {
                "languages": ["yaml", "json", "hcl", "bash", "python", "go"],
                "frameworks": {
                    "yaml": ["kubernetes", "docker-compose", "ansible", "helm"],
                    "json": ["terraform", "cloudformation"],
                    "hcl": ["terraform", "nomad"]
                },
                "indicators": [
                    "infra", "infrastructure", "terraform", "kubernetes", "docker",
                    "ansible", "helm", "ci", "cd", "pipeline", "deployment"
                ],
                "config_files": [
                    "Dockerfile", "docker-compose.yml", "kubernetes", ".gitlab-ci.yml",
                    "Jenkinsfile", "terraform.tf", "main.tf", "ansible.cfg", "Vagrantfile"
                ]
            },
            "mobile": {
                "languages": ["java", "kotlin", "swift", "objective-c", "dart"],
                "frameworks": {
                    "java": ["android"],
                    "kotlin": ["android"],
                    "swift": ["ios"],
                    "dart": ["flutter"]
                },
                "indicators": [
                    "mobile", "android", "ios", "app", "apk", "ipa"
                ],
                "config_files": [
                    "AndroidManifest.xml", "build.gradle", "Podfile", "pubspec.yaml"
                ]
            },
            "data_science": {
                "languages": ["python", "r", "julia"],
                "frameworks": {
                    "python": ["pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "jupyter"]
                },
                "indicators": [
                    "data", "ml", "machine-learning", "ai", "analytics", "notebook",
                    "model", "training", "prediction", "dataset"
                ],
                "config_files": [
                    "requirements.txt", "environment.yml", "setup.py", "Pipfile"
                ]
            },
            "library": {
                "languages": ["python", "javascript", "typescript", "java", "go", "rust"],
                "indicators": [
                    "lib", "library", "sdk", "package", "module", "utility"
                ],
                "config_files": [
                    "setup.py", "package.json", "Cargo.toml", "go.mod", "pom.xml"
                ]
            }
        }

    async def classify_project(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """
        Classify a project based on its structure and files.

        Args:
            repo_path: Path to the repository
            repo_id: Repository identifier

        Returns:
            Dictionary with classification results
        """
        try:
            # Analyze repository structure
            file_structure = await self._analyze_file_structure(repo_path)
            detected_languages = self._detect_languages(file_structure)
            detected_frameworks = self._detect_frameworks(file_structure, detected_languages)

            # Calculate classification scores
            classification_scores = self._calculate_classification_scores(
                file_structure, detected_languages, detected_frameworks
            )

            # Determine primary and secondary classifications
            primary_type, primary_score = self._get_primary_classification(classification_scores)
            secondary_types = self._get_secondary_classifications(classification_scores, primary_type)

            # Generate detailed analysis
            analysis = {
                "repo_id": repo_id,
                "repo_path": repo_path,
                "primary_type": primary_type,
                "primary_score": primary_score,
                "secondary_types": secondary_types,
                "classification_scores": classification_scores,
                "detected_languages": detected_languages,
                "detected_frameworks": detected_frameworks,
                "file_structure": file_structure,
                "confidence": self._calculate_confidence(classification_scores)
            }

            return analysis

        except Exception as e:
            return {
                "repo_id": repo_id,
                "error": str(e),
                "primary_type": "unknown",
                "confidence": 0.0
            }

    async def _analyze_file_structure(self, repo_path: str) -> Dict[str, Any]:
        """Analyze the file structure of the repository."""
        structure = {
            "total_files": 0,
            "directories": [],
            "languages": {},
            "config_files": [],
            "documentation": [],
            "tests": [],
            "source_files": []
        }

        try:
            path = Path(repo_path)
            if not path.exists():
                return structure

            for file_path in path.rglob('*'):
                if file_path.is_file():
                    structure["total_files"] += 1

                    # Track directories
                    rel_path = file_path.relative_to(path)
                    if len(rel_path.parts) > 1:
                        structure["directories"].append(str(rel_path.parent))

                    # Classify file type
                    file_str = str(file_path)
                    if self._is_config_file(file_str):
                        structure["config_files"].append(file_str)
                    elif self._is_documentation(file_str):
                        structure["documentation"].append(file_str)
                    elif self._is_test_file(file_str):
                        structure["tests"].append(file_str)
                    else:
                        structure["source_files"].append(file_str)

                        # Count by language
                        lang = self._detect_file_language(file_str)
                        if lang:
                            structure["languages"][lang] = structure["languages"].get(lang, 0) + 1

            # Remove duplicates and sort
            structure["directories"] = list(set(structure["directories"]))
            structure["directories"].sort()

        except Exception as e:
            print(f"Error analyzing file structure: {e}")

        return structure

    def _is_config_file(self, file_path: str) -> bool:
        """Check if file is a configuration file."""
        config_patterns = [
            r'.*\.config\..*', r'.*\.conf.*', r'.*\.ini.*', r'.*\.yml.*', r'.*\.yaml.*',
            r'.*\.json.*', r'.*\.xml.*', r'.*\.properties.*', r'.*\.toml.*',
            r'Dockerfile.*', r'docker-compose.*', r'package\.json', r'requirements\.txt',
            r'setup\.py', r'Pipfile', r'poetry\.lock', r'yarn\.lock', r'pom\.xml',
            r'build\.gradle', r'tsconfig\.json', r'webpack\.config\..*'
        ]

        return any(re.match(pattern, file_path, re.IGNORECASE) for pattern in config_patterns)

    def _is_documentation(self, file_path: str) -> bool:
        """Check if file is documentation."""
        doc_patterns = [
            r'.*\.md', r'.*\.rst', r'.*\.txt', r'.*\.adoc', r'README.*', r'CHANGELOG.*',
            r'DOCS.*', r'docs.*', r'.*\.wiki.*'
        ]

        return any(re.match(pattern, file_path, re.IGNORECASE) for pattern in doc_patterns)

    def _is_test_file(self, file_path: str) -> bool:
        """Check if file is a test file."""
        test_patterns = [
            r'.*test.*\.py', r'.*test.*\.js', r'.*test.*\.ts', r'.*test.*\.java',
            r'.*spec.*\.js', r'.*spec.*\.ts', r'.*_test\.go', r'.*Test\.java',
            r'tests.*', r'spec.*', r'__tests__.*'
        ]

        return any(re.search(pattern, file_path, re.IGNORECASE) for pattern in test_patterns)

    def _detect_file_language(self, file_path: str) -> Optional[str]:
        """Detect programming language from file extension."""
        ext_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.tsx': 'typescript',
            '.java': 'java',
            '.cs': 'csharp',
            '.cpp': 'cpp',
            '.c': 'c',
            '.go': 'go',
            '.rs': 'rust',
            '.php': 'php',
            '.rb': 'ruby',
            '.scala': 'scala',
            '.kt': 'kotlin',
            '.swift': 'swift',
            '.dart': 'dart',
            '.r': 'r',
            '.jl': 'julia',
            '.hs': 'haskell',
            '.ml': 'ocaml',
            '.fs': 'fsharp'
        }

        path = Path(file_path)
        return ext_map.get(path.suffix.lower())

    def _detect_languages(self, file_structure: Dict[str, Any]) -> List[str]:
        """Detect primary languages in the project."""
        languages = file_structure.get("languages", {})
        if not languages:
            return []

        # Sort by file count
        sorted_langs = sorted(languages.items(), key=lambda x: x[1], reverse=True)
        return [lang for lang, count in sorted_langs]

    def _detect_frameworks(self, file_structure: Dict[str, Any], languages: List[str]) -> Dict[str, List[str]]:
        """Detect frameworks used in the project."""
        frameworks = {}
        config_files = file_structure.get("config_files", [])

        for lang in languages:
            frameworks[lang] = []
            lang_patterns = self.classification_patterns.get(lang, {}).get("frameworks", {})

            # Check config files for framework indicators
            for config_file in config_files:
                if config_file.endswith('.json'):
                    try:
                        with open(config_file, 'r') as f:
                            content = f.read().lower()
                            for framework in lang_patterns:
                                if framework.lower() in content:
                                    if framework not in frameworks[lang]:
                                        frameworks[lang].append(framework)
                    except:
                        pass
                elif config_file.endswith(('.txt', '.cfg', '.ini')):
                    try:
                        with open(config_file, 'r') as f:
                            content = f.read().lower()
                            for framework in lang_patterns:
                                if framework.lower() in content:
                                    if framework not in frameworks[lang]:
                                        frameworks[lang].append(framework)
                    except:
                        pass

        return frameworks

    def _calculate_classification_scores(self, file_structure: Dict[str, Any],
                                       languages: List[str], frameworks: Dict[str, List[str]]) -> Dict[str, float]:
        """Calculate classification scores for each project type."""
        scores = {}

        for project_type, patterns in self.classification_patterns.items():
            score = 0.0

            # Language match (40% weight)
            type_languages = set(patterns.get("languages", []))
            detected_langs = set(languages)
            lang_overlap = len(type_languages.intersection(detected_langs))
            if lang_overlap > 0:
                score += 0.4 * (lang_overlap / max(len(type_languages), 1))

            # Framework match (30% weight)
            framework_count = sum(len(fw_list) for fw_list in frameworks.values())
            if framework_count > 0:
                score += 0.3

            # Config files match (20% weight)
            config_files = file_structure.get("config_files", [])
            type_configs = set(patterns.get("config_files", []))
            config_matches = 0
            for config_file in config_files:
                config_name = Path(config_file).name.lower()
                if any(config_name.startswith(tc.lower()) or tc.lower() in config_name
                      for tc in type_configs):
                    config_matches += 1
            if config_matches > 0:
                score += 0.2 * min(config_matches / len(config_files), 1.0)

            # Indicator words in file names and paths (10% weight)
            indicators = patterns.get("indicators", [])
            indicator_matches = 0
            all_files = (file_structure.get("source_files", []) +
                        file_structure.get("directories", []))
            for file_path in all_files:
                file_lower = file_path.lower()
                for indicator in indicators:
                    if indicator.lower() in file_lower:
                        indicator_matches += 1
                        break
            if indicator_matches > 0:
                score += 0.1 * min(indicator_matches / len(all_files), 1.0)

            scores[project_type] = min(score, 1.0)  # Cap at 1.0

        return scores

    def _get_primary_classification(self, scores: Dict[str, float]) -> tuple:
        """Get the primary classification."""
        if not scores:
            return "unknown", 0.0

        primary_type = max(scores.items(), key=lambda x: x[1])
        return primary_type

    def _get_secondary_classifications(self, scores: Dict[str, float],
                                     primary_type: str) -> List[Dict[str, Any]]:
        """Get secondary classifications."""
        secondary = []
        for project_type, score in scores.items():
            if project_type != primary_type and score > 0.2:  # Threshold for secondary
                secondary.append({
                    "type": project_type,
                    "score": score
                })

        # Sort by score descending
        secondary.sort(key=lambda x: x["score"], reverse=True)
        return secondary[:3]  # Top 3 secondary types

    def _calculate_confidence(self, scores: Dict[str, float]) -> float:
        """Calculate overall confidence in the classification."""
        if not scores:
            return 0.0

        max_score = max(scores.values())
        total_score = sum(scores.values())

        # Confidence based on how much the top score dominates
        if max_score >= 0.7:
            return 0.9
        elif max_score >= 0.5:
            return 0.7
        elif max_score >= 0.3:
            return 0.5
        else:
            return 0.3

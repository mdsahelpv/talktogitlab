import os
import re
from typing import Dict, List, Any, Optional, Set, Tuple
from pathlib import Path
import json
from collections import Counter

class LanguageDetector:
    """Advanced language detection for code repositories."""

    def __init__(self):
        self.language_patterns = self._load_language_patterns()
        self.file_extension_map = self._load_extension_map()

    def _load_language_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Load language detection patterns."""
        return {
            "python": {
                "extensions": [".py", ".pyx", ".pyw", ".pyi"],
                "filenames": ["setup.py", "requirements.txt", "Pipfile", "pyproject.toml"],
                "shebangs": ["#!/usr/bin/env python", "#!/usr/bin/python"],
                "imports": ["import ", "from "],
                "keywords": ["def ", "class ", "if __name__ == '__main__':"]
            },
            "javascript": {
                "extensions": [".js", ".jsx", ".mjs"],
                "filenames": ["package.json", "yarn.lock", "webpack.config.js"],
                "keywords": ["function ", "const ", "let ", "var ", "=> ", "import ", "export "]
            },
            "typescript": {
                "extensions": [".ts", ".tsx", ".d.ts"],
                "filenames": ["tsconfig.json", "tslint.json"],
                "keywords": ["interface ", "type ", "enum ", ": string", ": number", ": boolean"]
            },
            "java": {
                "extensions": [".java"],
                "filenames": ["pom.xml", "build.gradle"],
                "keywords": ["public class ", "import java.", "public static void main"]
            },
            "csharp": {
                "extensions": [".cs"],
                "filenames": ["*.csproj", "*.sln"],
                "keywords": ["using System;", "namespace ", "public class "]
            },
            "cpp": {
                "extensions": [".cpp", ".cc", ".cxx", ".c++", ".hpp", ".hxx", ".h"],
                "keywords": ["#include ", "int main(", "std::", "cout <<"]
            },
            "go": {
                "extensions": [".go"],
                "filenames": ["go.mod", "go.sum"],
                "keywords": ["package ", "import (", "func ", "go mod"]
            },
            "rust": {
                "extensions": [".rs"],
                "filenames": ["Cargo.toml", "Cargo.lock"],
                "keywords": ["fn main()", "use ", "let ", "println!("]
            },
            "php": {
                "extensions": [".php"],
                "filenames": ["composer.json", "artisan"],
                "keywords": ["<?php", "namespace ", "use ", "function ", "$_"]
            },
            "ruby": {
                "extensions": [".rb"],
                "filenames": ["Gemfile", "Rakefile"],
                "keywords": ["require ", "def ", "class ", "gem "]
            },
            "scala": {
                "extensions": [".scala"],
                "filenames": ["build.sbt"],
                "keywords": ["object ", "class ", "def ", "val ", "var "]
            },
            "kotlin": {
                "extensions": [".kt", ".kts"],
                "keywords": ["fun main()", "val ", "var ", "class "]
            },
            "swift": {
                "extensions": [".swift"],
                "keywords": ["import UIKit", "func ", "let ", "var ", "class "]
            },
            "dart": {
                "extensions": [".dart"],
                "filenames": ["pubspec.yaml"],
                "keywords": ["void main()", "import 'dart:", "class "]
            },
            "r": {
                "extensions": [".r", ".R"],
                "keywords": ["library(", "<- ", "print("]
            },
            "julia": {
                "extensions": [".jl"],
                "keywords": ["using ", "function ", "struct "]
            },
            "yaml": {
                "extensions": [".yml", ".yaml"],
                "keywords": ["---", "apiVersion:", "kind:"]
            },
            "json": {
                "extensions": [".json"],
                "patterns": [r'{\s*"']
            },
            "xml": {
                "extensions": [".xml"],
                "patterns": [r'<\?xml', r'<[a-zA-Z]']
            },
            "sql": {
                "extensions": [".sql"],
                "keywords": ["SELECT ", "INSERT ", "UPDATE ", "CREATE TABLE"]
            },
            "shell": {
                "extensions": [".sh", ".bash", ".zsh"],
                "shebangs": ["#!/bin/bash", "#!/bin/sh", "#!/usr/bin/env bash"],
                "keywords": ["#!/", "echo ", "if [", "for "]
            },
            "dockerfile": {
                "filenames": ["Dockerfile", "docker-compose.yml"],
                "keywords": ["FROM ", "RUN ", "COPY ", "ADD "]
            },
            "makefile": {
                "filenames": ["Makefile", "makefile"],
                "keywords": ["all:", ".PHONY:", "clean:"]
            },
            "html": {
                "extensions": [".html", ".htm"],
                "patterns": [r'<html', r'<!DOCTYPE html']
            },
            "css": {
                "extensions": [".css", ".scss", ".sass", ".less"],
                "keywords": [".class {", "#id {", "@media"]
            }
        }

    def _load_extension_map(self) -> Dict[str, str]:
        """Load file extension to language mapping."""
        ext_map = {}
        for lang, patterns in self.language_patterns.items():
            for ext in patterns.get("extensions", []):
                ext_map[ext] = lang

            # Also map filenames
            for filename in patterns.get("filenames", []):
                if "*" in filename:
                    # Handle wildcards like *.csproj
                    ext_map[filename.replace("*", "").replace(".", "")] = lang
                else:
                    ext_map[filename] = lang

        return ext_map

    async def detect_languages(self, repo_path: str) -> Dict[str, Any]:
        """Detect programming languages used in a repository."""
        try:
            language_stats = {}
            total_files = 0
            total_lines = 0

            path = Path(repo_path)
            if not path.exists():
                return {"error": "Repository path does not exist"}

            # Scan all files
            for file_path in path.rglob('*'):
                if file_path.is_file():
                    total_files += 1

                    # Detect language for this file
                    lang, confidence = self._detect_file_language(file_path)

                    if lang:
                        if lang not in language_stats:
                            language_stats[lang] = {
                                "files": 0,
                                "lines": 0,
                                "confidence_sum": 0
                            }

                        language_stats[lang]["files"] += 1
                        language_stats[lang]["confidence_sum"] += confidence

                        # Count lines
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                lines = len(f.readlines())
                                language_stats[lang]["lines"] += lines
                                total_lines += lines
                        except:
                            pass

            # Calculate averages and percentages
            result = {
                "total_files": total_files,
                "total_lines": total_lines,
                "languages": []
            }

            for lang, stats in language_stats.items():
                avg_confidence = stats["confidence_sum"] / stats["files"]
                file_percentage = (stats["files"] / total_files) * 100 if total_files > 0 else 0
                line_percentage = (stats["lines"] / total_lines) * 100 if total_lines > 0 else 0

                result["languages"].append({
                    "name": lang,
                    "files": stats["files"],
                    "lines": stats["lines"],
                    "file_percentage": round(file_percentage, 2),
                    "line_percentage": round(line_percentage, 2),
                    "avg_confidence": round(avg_confidence, 2)
                })

            # Sort by file count
            result["languages"].sort(key=lambda x: x["files"], reverse=True)

            return result

        except Exception as e:
            return {"error": str(e)}

    def _detect_file_language(self, file_path: Path) -> Tuple[Optional[str], float]:
        """Detect language for a single file."""
        try:
            # Check file extension first
            lang_from_ext = self.file_extension_map.get(file_path.suffix.lower())
            if lang_from_ext:
                return lang_from_ext, 0.9

            # Check filename
            lang_from_name = self.file_extension_map.get(file_path.name.lower())
            if lang_from_name:
                return lang_from_name, 0.9

            # Read file content for deeper analysis
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read(2048)  # Read first 2KB

                # Check for language patterns
                for lang, patterns in self.language_patterns.items():
                    confidence = self._calculate_language_confidence(content, patterns)
                    if confidence > 0.5:
                        return lang, confidence

            except:
                pass

        except Exception as e:
            print(f"Error detecting language for {file_path}: {e}")

        return None, 0.0

    def _calculate_language_confidence(self, content: str, patterns: Dict[str, Any]) -> float:
        """Calculate confidence score for a language based on content patterns."""
        confidence = 0.0
        content_lower = content.lower()

        # Check shebangs (high confidence)
        for shebang in patterns.get("shebangs", []):
            if shebang in content:
                confidence += 0.5

        # Check imports/keywords (medium confidence)
        for keyword in patterns.get("keywords", []):
            if keyword.lower() in content_lower:
                confidence += 0.1

        # Check regex patterns (high confidence)
        for pattern in patterns.get("patterns", []):
            if re.search(pattern, content, re.IGNORECASE):
                confidence += 0.3

        return min(confidence, 1.0)

class FrameworkDetector:
    """Framework detection for code repositories."""

    def __init__(self):
        self.framework_patterns = self._load_framework_patterns()

    def _load_framework_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Load framework detection patterns."""
        return {
            # Python frameworks
            "django": {
                "language": "python",
                "indicators": ["django", "Django"],
                "files": ["manage.py", "settings.py", "urls.py"],
                "imports": ["django", "from django"],
                "config_files": ["requirements.txt", "Pipfile"]
            },
            "flask": {
                "language": "python",
                "indicators": ["flask", "Flask"],
                "imports": ["flask", "from flask"],
                "config_files": ["requirements.txt", "Pipfile"]
            },
            "fastapi": {
                "language": "python",
                "indicators": ["fastapi", "FastAPI"],
                "imports": ["fastapi", "from fastapi"],
                "config_files": ["requirements.txt", "pyproject.toml"]
            },

            # JavaScript/TypeScript frameworks
            "react": {
                "language": ["javascript", "typescript"],
                "indicators": ["react", "React"],
                "files": ["package.json"],
                "imports": ["react", "from 'react'", "import React"],
                "config_files": ["package.json"]
            },
            "vue": {
                "language": ["javascript", "typescript"],
                "indicators": ["vue", "Vue"],
                "files": ["package.json", "vue.config.js"],
                "config_files": ["package.json"]
            },
            "angular": {
                "language": ["javascript", "typescript"],
                "indicators": ["angular", "Angular", "@angular"],
                "files": ["angular.json", "package.json"],
                "config_files": ["package.json"]
            },
            "express": {
                "language": "javascript",
                "indicators": ["express", "Express"],
                "imports": ["express", "require('express')"],
                "config_files": ["package.json"]
            },
            "nextjs": {
                "language": ["javascript", "typescript"],
                "indicators": ["next", "Next"],
                "files": ["next.config.js", "package.json"],
                "config_files": ["package.json"]
            },

            # Java frameworks
            "spring": {
                "language": "java",
                "indicators": ["spring", "Spring", "@SpringBootApplication"],
                "files": ["pom.xml", "build.gradle"],
                "config_files": ["pom.xml", "build.gradle"]
            },

            # .NET frameworks
            "asp.net": {
                "language": "csharp",
                "indicators": ["asp.net", "ASP.NET", "Microsoft.AspNetCore"],
                "files": ["*.csproj", "Program.cs", "Startup.cs"],
                "config_files": ["*.csproj"]
            },

            # Go frameworks
            "gin": {
                "language": "go",
                "indicators": ["gin", "gin-gonic"],
                "imports": ["github.com/gin-gonic/gin"],
                "config_files": ["go.mod"]
            },

            # PHP frameworks
            "laravel": {
                "language": "php",
                "indicators": ["laravel", "Laravel"],
                "files": ["artisan", "composer.json"],
                "config_files": ["composer.json"]
            },

            # Ruby frameworks
            "rails": {
                "language": "ruby",
                "indicators": ["rails", "Rails"],
                "files": ["Gemfile", "config/routes.rb"],
                "config_files": ["Gemfile"]
            },

            # Infrastructure frameworks
            "terraform": {
                "language": "hcl",
                "indicators": ["terraform", "Terraform"],
                "files": ["*.tf", "terraform.tfstate"],
                "config_files": ["*.tf"]
            },
            "kubernetes": {
                "language": "yaml",
                "indicators": ["kubernetes", "k8s", "apiVersion"],
                "files": ["*.yaml", "*.yml"],
                "patterns": ["apiVersion:", "kind:"]
            },
            "docker": {
                "language": "dockerfile",
                "indicators": ["docker", "Docker"],
                "files": ["Dockerfile", "docker-compose.yml"]
            }
        }

    async def detect_frameworks(self, repo_path: str, detected_languages: List[str]) -> Dict[str, Any]:
        """Detect frameworks used in a repository."""
        try:
            framework_stats = {}
            path = Path(repo_path)

            if not path.exists():
                return {"error": "Repository path does not exist"}

            # Check each framework
            for framework_name, framework_info in self.framework_patterns.items():
                required_languages = framework_info.get("language", [])
                if isinstance(required_languages, str):
                    required_languages = [required_languages]

                # Only check frameworks for detected languages
                if not any(lang in detected_languages for lang in required_languages):
                    continue

                confidence = await self._check_framework_presence(path, framework_info)
                if confidence > 0.3:  # Threshold for detection
                    framework_stats[framework_name] = {
                        "confidence": round(confidence, 2),
                        "language": framework_info["language"],
                        "category": self._categorize_framework(framework_name)
                    }

            # Group by category and sort
            result = {
                "frameworks": [],
                "categories": {}
            }

            for fw_name, stats in framework_stats.items():
                result["frameworks"].append({
                    "name": fw_name,
                    "confidence": stats["confidence"],
                    "language": stats["language"],
                    "category": stats["category"]
                })

                if stats["category"] not in result["categories"]:
                    result["categories"][stats["category"]] = []
                result["categories"][stats["category"]].append(fw_name)

            # Sort frameworks by confidence
            result["frameworks"].sort(key=lambda x: x["confidence"], reverse=True)

            return result

        except Exception as e:
            return {"error": str(e)}

    async def _check_framework_presence(self, repo_path: Path, framework_info: Dict[str, Any]) -> float:
        """Check if a framework is present in the repository."""
        confidence = 0.0

        try:
            # Check for specific files
            for file_pattern in framework_info.get("files", []):
                if "*" in file_pattern:
                    # Handle wildcards
                    matches = list(repo_path.glob(f"**/{file_pattern}"))
                    if matches:
                        confidence += 0.4
                else:
                    if (repo_path / file_pattern).exists():
                        confidence += 0.4

            # Check config files for framework mentions
            for config_file in framework_info.get("config_files", []):
                if "*" in config_file:
                    matches = list(repo_path.glob(f"**/{config_file}"))
                    config_files_to_check = matches
                else:
                    config_files_to_check = [repo_path / config_file] if (repo_path / config_file).exists() else []

                for config_path in config_files_to_check:
                    if config_path.exists():
                        try:
                            with open(config_path, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read().lower()

                            for indicator in framework_info.get("indicators", []):
                                if indicator.lower() in content:
                                    confidence += 0.3
                                    break
                        except:
                            pass

            # Check source files for imports
            for import_pattern in framework_info.get("imports", []):
                found = False
                for ext in [".py", ".js", ".ts", ".java", ".cs", ".go", ".php", ".rb"]:
                    for source_file in repo_path.glob(f"**/*{ext}"):
                        try:
                            with open(source_file, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read(1024)  # Check first 1KB
                                if import_pattern in content:
                                    confidence += 0.3
                                    found = True
                                    break
                        except:
                            pass
                    if found:
                        break

            # Check for regex patterns
            for pattern in framework_info.get("patterns", []):
                found = False
                for file_path in repo_path.glob("**/*"):
                    if file_path.is_file():
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read(1024)
                                if re.search(pattern, content, re.IGNORECASE):
                                    confidence += 0.2
                                    found = True
                                    break
                        except:
                            pass
                    if found:
                        break

        except Exception as e:
            print(f"Error checking framework presence: {e}")

        return min(confidence, 1.0)

    def _categorize_framework(self, framework_name: str) -> str:
        """Categorize a framework by type."""
        categories = {
            # Web frameworks
            "django": "web", "flask": "web", "fastapi": "web", "express": "web",
            "laravel": "web", "rails": "web", "spring": "web", "asp.net": "web",

            # Frontend frameworks
            "react": "frontend", "vue": "frontend", "angular": "frontend", "nextjs": "frontend",

            # Infrastructure
            "terraform": "infrastructure", "kubernetes": "infrastructure", "docker": "infrastructure",

            # Go frameworks
            "gin": "web"
        }

        return categories.get(framework_name, "library")

# Combined detector class
class LanguageFrameworkDetector:
    """Combined language and framework detection."""

    def __init__(self):
        self.language_detector = LanguageDetector()
        self.framework_detector = FrameworkDetector()

    async def detect_languages_and_frameworks(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """Detect both languages and frameworks in a repository."""
        try:
            # Detect languages
            language_result = await self.language_detector.detect_languages(repo_path)

            if "error" in language_result:
                return language_result

            # Extract language names for framework detection
            detected_languages = [lang["name"] for lang in language_result.get("languages", [])]

            # Detect frameworks
            framework_result = await self.framework_detector.detect_frameworks(repo_path, detected_languages)

            # Combine results
            result = {
                "repo_id": repo_id,
                "repo_path": repo_path,
                "languages": language_result,
                "frameworks": framework_result,
                "summary": {
                    "primary_language": detected_languages[0] if detected_languages else None,
                    "total_languages": len(detected_languages),
                    "total_frameworks": len(framework_result.get("frameworks", [])),
                    "categories": framework_result.get("categories", {})
                }
            }

            return result

        except Exception as e:
            return {
                "repo_id": repo_id,
                "error": str(e)
            }

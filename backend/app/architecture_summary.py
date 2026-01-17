import os
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime

from .llm_providers import llm_manager
from .language_framework_detection import LanguageFrameworkDetector
from .project_classification_utils import ProjectClassifier
from .database import db_manager

class ArchitectureSummarizer:
    """Generates AI-powered architecture summaries for repositories."""

    def __init__(self):
        self.lang_detector = LanguageFrameworkDetector()
        self.classifier = ProjectClassifier()

    async def generate_architecture_summary(self, repo_path: str, repo_id: str,
                                          detail_level: str = "comprehensive") -> Dict[str, Any]:
        """
        Generate an AI-powered architecture summary for a repository.

        Args:
            repo_path: Path to the repository
            repo_id: Repository identifier
            detail_level: Level of detail ("overview", "detailed", "comprehensive")

        Returns:
            Dictionary containing architecture summary
        """
        try:
            # Gather all available information about the repository
            repo_info = await self._gather_repository_information(repo_path, repo_id)

            # Generate different levels of summaries
            summaries = {}

            if detail_level in ["overview", "comprehensive"]:
                summaries["overview"] = await self._generate_overview_summary(repo_info)

            if detail_level in ["detailed", "comprehensive"]:
                summaries["detailed"] = await self._generate_detailed_summary(repo_info)

            if detail_level == "comprehensive":
                summaries["technical"] = await self._generate_technical_summary(repo_info)

            # Generate recommendations
            recommendations = await self._generate_recommendations(repo_info)

            result = {
                "repo_id": repo_id,
                "repo_path": repo_path,
                "generated_at": datetime.now().isoformat(),
                "detail_level": detail_level,
                "summaries": summaries,
                "recommendations": recommendations,
                "metadata": repo_info
            }

            # Store in database
            db_manager.create_or_update_repository_index(
                repo_id=repo_id,
                architecture_summary=result
            )

            return result

        except Exception as e:
            return {
                "repo_id": repo_id,
                "error": str(e),
                "generated_at": datetime.now().isoformat()
            }

    async def _gather_repository_information(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """Gather comprehensive information about the repository."""
        info = {
            "classification": {},
            "languages": {},
            "frameworks": {},
            "structure": {},
            "key_files": {},
            "patterns": {}
        }

        try:
            # Get existing analysis from database if available
            repo_index = db_manager.get_repository_index(repo_id)
            if repo_index:
                info["classification"] = {
                    "primary_type": repo_index.project_type,
                    "languages": repo_index.languages or [],
                    "frameworks": repo_index.frameworks or []
                }

            # Perform fresh analysis
            lang_framework_analysis = await self.lang_detector.detect_languages_and_frameworks(repo_path, repo_id)
            classification = await self.classifier.classify_project(repo_path, repo_id)

            # Merge with database info
            info["languages"] = lang_framework_analysis.get("languages", {})
            info["frameworks"] = lang_framework_analysis.get("frameworks", {})
            info["classification"].update(classification)

            # Analyze repository structure
            info["structure"] = await self._analyze_repository_structure(repo_path)

            # Identify key files and entry points
            info["key_files"] = await self._identify_key_files(repo_path, info)

            # Detect architectural patterns
            info["patterns"] = await self._detect_architectural_patterns(repo_path, info)

        except Exception as e:
            print(f"Error gathering repository information: {e}")

        return info

    async def _analyze_repository_structure(self, repo_path: str) -> Dict[str, Any]:
        """Analyze the overall structure of the repository."""
        structure = {
            "total_files": 0,
            "directories": [],
            "depth": 0,
            "has_docs": False,
            "has_tests": False,
            "has_ci_cd": False,
            "has_docker": False,
            "has_infrastructure": False
        }

        try:
            path = Path(repo_path)
            if not path.exists():
                return structure

            # Count files and directories
            dirs = []
            for item in path.rglob('*'):
                if item.is_file():
                    structure["total_files"] += 1

                    # Check for documentation
                    if any(doc in str(item).lower() for doc in ['readme', 'docs', 'wiki', '.md', '.rst']):
                        structure["has_docs"] = True

                    # Check for tests
                    if any(test in str(item).lower() for test in ['test', 'spec', '__tests__']):
                        structure["has_tests"] = True

                    # Check for CI/CD
                    if any(ci in str(item).lower() for ci in ['.github/workflows', '.gitlab-ci', 'jenkins', 'circleci']):
                        structure["has_ci_cd"] = True

                    # Check for Docker
                    if 'dockerfile' in str(item).name.lower() or 'docker-compose' in str(item).name.lower():
                        structure["has_docker"] = True

                    # Check for infrastructure
                    if any(infra in str(item).suffix.lower() for infra in ['.tf', '.yml', '.yaml']):
                        structure["has_infrastructure"] = True

                elif item.is_dir():
                    rel_path = item.relative_to(path)
                    dirs.append(str(rel_path))

            structure["directories"] = dirs[:20]  # Limit to first 20 directories
            structure["depth"] = max(len(d.split('/')) for d in dirs) if dirs else 0

        except Exception as e:
            print(f"Error analyzing repository structure: {e}")

        return structure

    async def _identify_key_files(self, repo_path: str, repo_info: Dict[str, Any]) -> Dict[str, Any]:
        """Identify key files and potential entry points."""
        key_files = {
            "entry_points": [],
            "config_files": [],
            "main_files": [],
            "api_files": []
        }

        try:
            path = Path(repo_path)
            primary_lang = None

            # Get primary language
            languages = repo_info.get("languages", {}).get("languages", [])
            if languages:
                primary_lang = languages[0].get("name")

            # Look for common entry points based on language
            entry_patterns = {
                "python": ["main.py", "__main__.py", "app.py", "run.py", "manage.py"],
                "javascript": ["index.js", "app.js", "server.js", "main.js"],
                "typescript": ["index.ts", "app.ts", "server.ts", "main.ts"],
                "java": ["Main.java", "Application.java"],
                "csharp": ["Program.cs", "Startup.cs"],
                "go": ["main.go", "cmd/main.go"],
                "rust": ["main.rs", "lib.rs"]
            }

            if primary_lang and primary_lang in entry_patterns:
                for pattern in entry_patterns[primary_lang]:
                    matches = list(path.glob(f"**/{pattern}"))
                    if matches:
                        key_files["entry_points"].extend([str(m.relative_to(path)) for m in matches])

            # Look for API-related files
            api_patterns = ["api", "routes", "controllers", "handlers", "endpoints"]
            for pattern in api_patterns:
                matches = list(path.glob(f"**/*{pattern}*"))
                if matches:
                    key_files["api_files"].extend([str(m.relative_to(path)) for m in matches[:5]])  # Limit results

            # Look for main application files
            main_patterns = ["app", "application", "core", "main", "index"]
            for pattern in main_patterns:
                if primary_lang:
                    ext = self._get_language_extension(primary_lang)
                    if ext:
                        matches = list(path.glob(f"**/*{pattern}*{ext}"))
                        if matches:
                            key_files["main_files"].extend([str(m.relative_to(path)) for m in matches[:3]])

        except Exception as e:
            print(f"Error identifying key files: {e}")

        return key_files

    async def _detect_architectural_patterns(self, repo_path: str, repo_info: Dict[str, Any]) -> Dict[str, Any]:
        """Detect common architectural patterns in the codebase."""
        patterns = {
            "has_microservices": False,
            "has_monolith": False,
            "has_api_gateway": False,
            "has_message_queue": False,
            "has_database_layer": False,
            "has_caching": False,
            "has_authentication": False,
            "architecture_style": "unknown"
        }

        try:
            frameworks = repo_info.get("frameworks", {}).get("frameworks", [])
            structure = repo_info.get("structure", {})

            # Check frameworks for architectural indicators
            framework_names = [fw.get("name", "").lower() for fw in frameworks]

            # Microservices indicators
            if any(fw in ["kubernetes", "docker-compose", "istio", "consul"] for fw in framework_names):
                patterns["has_microservices"] = True

            # API Gateway indicators
            if any(fw in ["kong", "traefik", "nginx"] for fw in framework_names):
                patterns["has_api_gateway"] = True

            # Message queue indicators
            if any(fw in ["rabbitmq", "kafka", "redis", "nats"] for fw in framework_names):
                patterns["has_message_queue"] = True

            # Database layer indicators
            if any(fw in ["sqlalchemy", "hibernate", "mongoose", "typeorm"] for fw in framework_names):
                patterns["has_database_layer"] = True

            # Caching indicators
            if "redis" in framework_names or any(fw in ["memcached", "ehcache"] for fw in framework_names):
                patterns["has_caching"] = True

            # Authentication indicators
            if any(fw in ["jwt", "oauth", "spring-security", "passport"] for fw in framework_names):
                patterns["has_authentication"] = True

            # Directory structure analysis
            directories = structure.get("directories", [])
            dir_names = [d.lower() for d in directories]

            # Check for service-oriented structure
            if any(d in dir_names for d in ["services", "microservices", "apps", "modules"]):
                patterns["has_microservices"] = True

            # Determine overall architecture style
            if patterns["has_microservices"]:
                patterns["architecture_style"] = "microservices"
            elif len(frameworks) <= 2 and structure.get("total_files", 0) < 100:
                patterns["architecture_style"] = "monolith_simple"
            elif any(fw in ["django", "rails", "spring", "asp.net"] for fw in framework_names):
                patterns["architecture_style"] = "monolith_framework"
            else:
                patterns["architecture_style"] = "monolith_custom"

        except Exception as e:
            print(f"Error detecting architectural patterns: {e}")

        return patterns

    def _get_language_extension(self, language: str) -> Optional[str]:
        """Get typical file extension for a language."""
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

    async def _generate_overview_summary(self, repo_info: Dict[str, Any]) -> str:
        """Generate a high-level overview summary."""
        prompt = f"""
Based on the following repository analysis, generate a concise architectural overview (2-3 sentences) that describes what type of project this is and its main purpose.

Repository Information:
- Primary Type: {repo_info.get('classification', {}).get('primary_type', 'unknown')}
- Languages: {', '.join([lang.get('name', '') for lang in repo_info.get('languages', {}).get('languages', [])[:3]])}
- Frameworks: {', '.join([fw.get('name', '') for fw in repo_info.get('frameworks', {}).get('frameworks', [])[:3]])}
- Key Files: {len(repo_info.get('key_files', {}).get('entry_points', []))} entry points, {len(repo_info.get('key_files', {}).get('api_files', []))} API files
- Architecture Style: {repo_info.get('patterns', {}).get('architecture_style', 'unknown')}

Write a clear, professional summary suitable for stakeholders who need to understand the project quickly.
"""

        try:
            response = await llm_manager.generate(prompt)
            return response.content.strip() if hasattr(response, 'content') else str(response).strip()
        except Exception as e:
            return f"This appears to be a {repo_info.get('classification', {}).get('primary_type', 'software')} project using {', '.join([lang.get('name', '') for lang in repo_info.get('languages', {}).get('languages', [])[:2]])}."

    async def _generate_detailed_summary(self, repo_info: Dict[str, Any]) -> str:
        """Generate a detailed architectural summary."""
        prompt = f"""
Provide a detailed architectural description of this software project based on the analysis below. Include information about:

1. The project's main purpose and domain
2. Technology stack and key frameworks
3. Architecture style and patterns used
4. Key components and their responsibilities
5. Data flow and integration points

Repository Analysis:
- Type: {repo_info.get('classification', {}).get('primary_type', 'unknown')}
- Languages: {[lang.get('name', '') + f" ({lang.get('file_percentage', 0)}%)" for lang in repo_info.get('languages', {}).get('languages', [])[:5]]}
- Frameworks: {[fw.get('name', '') for fw in repo_info.get('frameworks', {}).get('frameworks', [])]}
- Structure: {repo_info.get('structure', {}).get('total_files', 0)} files, {len(repo_info.get('structure', {}).get('directories', []))} directories
- Patterns: {repo_info.get('patterns', {}).get('architecture_style', 'unknown')} architecture
- Key Components: {len(repo_info.get('key_files', {}).get('entry_points', []))} entry points, {len(repo_info.get('key_files', {}).get('api_files', []))} API endpoints

Write a comprehensive technical summary that would be useful for developers joining the project.
"""

        try:
            response = await llm_manager.generate(prompt)
            return response.content.strip() if hasattr(response, 'content') else str(response).strip()
        except Exception as e:
            return "Detailed architectural analysis could not be generated due to an error."

    async def _generate_technical_summary(self, repo_info: Dict[str, Any]) -> str:
        """Generate a technical deep-dive summary."""
        prompt = f"""
Provide a technical deep-dive analysis of this codebase's architecture. Focus on implementation details, design decisions, and technical considerations.

Technical Analysis:
- Language Distribution: {[f"{lang.get('name', '')}: {lang.get('file_percentage', 0)}% files, {lang.get('line_percentage', 0)}% lines" for lang in repo_info.get('languages', {}).get('languages', [])[:3]]}
- Framework Usage: {[f"{fw.get('name', '')} ({fw.get('language', '')}) - confidence: {fw.get('confidence', 0)}" for fw in repo_info.get('frameworks', {}).get('frameworks', [])]}
- Code Organization: {len(repo_info.get('structure', {}).get('directories', []))} top-level directories, depth: {repo_info.get('structure', {}).get('depth', 0)}
- Infrastructure: Docker={repo_info.get('structure', {}).get('has_docker', False)}, CI/CD={repo_info.get('structure', {}).get('has_ci_cd', False)}
- Quality Indicators: Tests={repo_info.get('structure', {}).get('has_tests', False)}, Documentation={repo_info.get('structure', {}).get('has_docs', False)}

Discuss:
1. Technology choices and rationale
2. Code organization and modularity
3. Development workflow and tooling
4. Scalability and maintainability considerations
5. Potential technical debt or improvement areas
"""

        try:
            response = await llm_manager.generate(prompt)
            return response.content.strip() if hasattr(response, 'content') else str(response).strip()
        except Exception as e:
            return "Technical deep-dive analysis could not be generated due to an error."

    async def _generate_recommendations(self, repo_info: Dict[str, Any]) -> List[str]:
        """Generate architectural recommendations."""
        prompt = f"""
Based on this repository analysis, provide 3-5 specific recommendations for improving the architecture, code quality, or development practices.

Consider:
- Missing test coverage if no tests detected
- Missing documentation if no docs detected
- Technology stack modernization opportunities
- Architecture scalability improvements
- Security best practices
- Development workflow enhancements

Repository Context:
- Type: {repo_info.get('classification', {}).get('primary_type', 'unknown')}
- Has Tests: {repo_info.get('structure', {}).get('has_tests', False)}
- Has Documentation: {repo_info.get('structure', {}).get('has_docs', False)}
- Has CI/CD: {repo_info.get('structure', {}).get('has_ci_cd', False)}
- Language Count: {len(repo_info.get('languages', {}).get('languages', []))}
- Framework Count: {len(repo_info.get('frameworks', {}).get('frameworks', []))}

Format as a list of actionable recommendations.
"""

        try:
            response = await llm_manager.generate(prompt)
            content = response.content.strip() if hasattr(response, 'content') else str(response).strip()

            # Parse into list
            recommendations = []
            for line in content.split('\n'):
                line = line.strip()
                if line and (line.startswith('-') or line.startswith('•') or line[0].isdigit()):
                    recommendations.append(line.lstrip('-•0123456789. '))

            return recommendations[:5]  # Limit to 5 recommendations

        except Exception as e:
            return ["Consider adding comprehensive test coverage", "Implement proper documentation", "Set up CI/CD pipeline"]

    async def _store_architecture_summary(self, repo_id: str, summary: Dict[str, Any]) -> None:
        """Store architecture summary in database."""
        try:
            # Update repository index with summary
            db_manager.create_or_update_repository_index(
                repo_id=repo_id,
                # Could add summary fields to the model if needed
            )
        except Exception as e:
            print(f"Error storing architecture summary: {e}")

    async def get_stored_summary(self, repo_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve stored architecture summary."""
        # In a full implementation, this would retrieve from database
        return None

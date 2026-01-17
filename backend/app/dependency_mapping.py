import os
import re
from typing import Dict, List, Any, Optional, Set, Tuple
from pathlib import Path
import json
from collections import defaultdict

from .language_framework_detection import LanguageFrameworkDetector

class DependencyMapper:
    """Maps dependencies between services, APIs, databases, and other components."""

    def __init__(self):
        self.lang_detector = LanguageFrameworkDetector()
        self.dependency_patterns = self._load_dependency_patterns()

    def _load_dependency_patterns(self) -> Dict[str, Any]:
        """Load patterns for detecting different types of dependencies."""
        return {
            "python": {
                "imports": {
                    "web_frameworks": {
                        "django": ["django"],
                        "flask": ["flask"],
                        "fastapi": ["fastapi"],
                        "tornado": ["tornado"]
                    },
                    "databases": {
                        "sqlalchemy": ["sqlalchemy"],
                        "django_orm": ["django.db"],
                        "peewee": ["peewee"],
                        "mongodb": ["pymongo"],
                        "redis": ["redis"]
                    },
                    "apis": {
                        "requests": ["requests"],
                        "httpx": ["httpx"],
                        "aiohttp": ["aiohttp"],
                        "grpc": ["grpc"]
                    },
                    "message_queues": {
                        "celery": ["celery"],
                        "kafka": ["kafka-python", "confluent-kafka"],
                        "rabbitmq": ["pika"],
                        "redis_queue": ["redis"]
                    }
                },
                "url_patterns": [
                    r'https?://[^\s\'"]+',
                    r'http://[^\s\'"]+',
                    r'postgresql://[^\s\'"]*',
                    r'mysql://[^\s\'"]*',
                    r'mongodb://[^\s\'"]*',
                    r'redis://[^\s\'"]*'
                ],
                "config_patterns": {
                    "databases": [
                        r'DATABASE_URL.*=.*[\'"]([^\'"]*)[\'"]',
                        r'SQLALCHEMY_DATABASE_URI.*=.*[\'"]([^\'"]*)[\'"]',
                        r'DB_HOST.*=.*[\'"]([^\'"]*)[\'"]'
                    ],
                    "apis": [
                        r'API_URL.*=.*[\'"]([^\'"]*)[\'"]',
                        r'BASE_URL.*=.*[\'"]([^\'"]*)[\'"]',
                        r'SERVICE_URL.*=.*[\'"]([^\'"]*)[\'"]'
                    ]
                }
            },
            "javascript": {
                "imports": {
                    "web_frameworks": {
                        "express": ["express"],
                        "koa": ["koa"],
                        "fastify": ["fastify"],
                        "nextjs": ["next"]
                    },
                    "databases": {
                        "mongoose": ["mongoose"],
                        "sequelize": ["sequelize"],
                        "typeorm": ["typeorm"],
                        "redis": ["redis", "ioredis"]
                    },
                    "apis": {
                        "axios": ["axios"],
                        "fetch": ["node-fetch", "isomorphic-fetch"],
                        "grpc": ["grpc", "@grpc/grpc-js"]
                    }
                },
                "url_patterns": [
                    r'https?://[^\s\'"`;]+',
                    r'process\.env\.[A-Z_]+_URL',
                    r'config\.[a-zA-Z_]+\.url'
                ]
            },
            "java": {
                "imports": {
                    "web_frameworks": {
                        "spring": ["org.springframework"],
                        "jersey": ["org.glassfish.jersey"],
                        "spark": ["spark"]
                    },
                    "databases": {
                        "hibernate": ["org.hibernate"],
                        "jpa": ["javax.persistence", "jakarta.persistence"],
                        "jdbc": ["java.sql"]
                    }
                }
            },
            "csharp": {
                "imports": {
                    "web_frameworks": {
                        "asp.net": ["Microsoft.AspNetCore", "System.Web"],
                        "nancy": ["Nancy"]
                    },
                    "databases": {
                        "entity_framework": ["Microsoft.EntityFrameworkCore"],
                        "ado.net": ["System.Data.SqlClient"]
                    }
                }
            },
            "go": {
                "imports": {
                    "web_frameworks": {
                        "gin": ["github.com/gin-gonic/gin"],
                        "echo": ["github.com/labstack/echo"],
                        "fiber": ["github.com/gofiber/fiber"]
                    },
                    "databases": {
                        "gorm": ["gorm.io/gorm"],
                        "pq": ["github.com/lib/pq"],
                        "redis": ["github.com/go-redis/redis"]
                    }
                }
            },
            "yaml": {
                "service_patterns": [
                    r'image:\s*([^:\s]+)',
                    r'service:\s*([^\s]+)',
                    r'container_name:\s*([^\s]+)'
                ],
                "config_patterns": {
                    "databases": [
                        r'postgres://[^\s\'"]*',
                        r'mysql://[^\s\'"]*',
                        r'mongodb://[^\s\'"]*',
                        r'redis://[^\s\'"]*'
                    ],
                    "apis": [
                        r'https?://[^\s\'"]+',
                        r'\$\{[^}]+\}'
                    ]
                }
            }
        }

    async def map_dependencies(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """
        Map dependencies for a repository.

        Args:
            repo_path: Path to the repository
            repo_id: Repository identifier

        Returns:
            Dictionary containing dependency mapping results
        """
        try:
            # Get language information
            lang_info = await self.lang_detector.detect_languages_and_frameworks(repo_path, repo_id)

            # Analyze dependencies
            dependencies = await self._analyze_dependencies(repo_path, lang_info)

            # Build dependency graph
            dependency_graph = self._build_dependency_graph(dependencies)

            result = {
                "repo_id": repo_id,
                "repo_path": repo_path,
                "dependencies": dependencies,
                "dependency_graph": dependency_graph,
                "summary": {
                    "total_dependencies": len(dependencies.get("all", [])),
                    "service_dependencies": len(dependencies.get("services", [])),
                    "database_dependencies": len(dependencies.get("databases", [])),
                    "api_dependencies": len(dependencies.get("apis", [])),
                    "external_services": len(dependencies.get("external_services", []))
                }
            }

            # Store in database
            db_manager.create_or_update_repository_index(
                repo_id=repo_id,
                dependencies=result["dependencies"],
                dependency_graph=result["dependency_graph"]
            )

            return result

        except Exception as e:
            return {
                "repo_id": repo_id,
                "error": str(e),
                "dependencies": {},
                "dependency_graph": {"nodes": [], "edges": []}
            }

    async def _analyze_dependencies(self, repo_path: str, lang_info: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze dependencies in the repository."""
        dependencies = {
            "services": [],
            "databases": [],
            "apis": [],
            "message_queues": [],
            "external_services": [],
            "internal_modules": [],
            "all": []
        }

        path = Path(repo_path)
        if not path.exists():
            return dependencies

        # Get primary language
        primary_lang = None
        languages = lang_info.get("languages", {}).get("languages", [])
        if languages:
            primary_lang = languages[0].get("name")

        # Analyze different file types
        await self._analyze_source_files(path, primary_lang, dependencies)
        await self._analyze_config_files(path, dependencies)
        await self._analyze_infrastructure_files(path, dependencies)

        # Remove duplicates and consolidate
        self._consolidate_dependencies(dependencies)

        return dependencies

    async def _analyze_source_files(self, repo_path: Path, primary_lang: str, dependencies: Dict[str, Any]):
        """Analyze source code files for dependencies."""
        if not primary_lang or primary_lang not in self.dependency_patterns:
            return

        patterns = self.dependency_patterns[primary_lang]

        # Find source files
        source_extensions = self._get_source_extensions(primary_lang)
        source_files = []
        for ext in source_extensions:
            source_files.extend(list(repo_path.glob(f"**/*{ext}")))

        # Analyze each source file
        for source_file in source_files[:50]:  # Limit for performance
            try:
                with open(source_file, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                # Analyze imports
                self._analyze_imports(content, primary_lang, dependencies)

                # Analyze URLs and connections
                self._analyze_urls(content, dependencies)

                # Analyze API calls
                self._analyze_api_calls(content, primary_lang, dependencies)

            except Exception as e:
                print(f"Error analyzing {source_file}: {e}")

    def _get_source_extensions(self, language: str) -> List[str]:
        """Get source file extensions for a language."""
        extensions = {
            "python": [".py"],
            "javascript": [".js", ".ts", ".jsx", ".tsx"],
            "java": [".java"],
            "csharp": [".cs"],
            "go": [".go"],
            "rust": [".rs"],
            "php": [".php"],
            "ruby": [".rb"]
        }
        return extensions.get(language, [])

    def _analyze_imports(self, content: str, language: str, dependencies: Dict[str, Any]):
        """Analyze import statements for dependencies."""
        patterns = self.dependency_patterns.get(language, {})

        for dep_type, frameworks in patterns.get("imports", {}).items():
            for framework, imports in frameworks.items():
                for import_pattern in imports:
                    if import_pattern in content:
                        if dep_type == "databases":
                            if framework not in [d.get("name") for d in dependencies["databases"]]:
                                dependencies["databases"].append({
                                    "name": framework,
                                    "type": dep_type,
                                    "language": language,
                                    "confidence": 0.9
                                })
                        elif dep_type == "apis":
                            if framework not in [d.get("name") for d in dependencies["apis"]]:
                                dependencies["apis"].append({
                                    "name": framework,
                                    "type": dep_type,
                                    "language": language,
                                    "confidence": 0.8
                                })
                        elif dep_type == "message_queues":
                            if framework not in [d.get("name") for d in dependencies["message_queues"]]:
                                dependencies["message_queues"].append({
                                    "name": framework,
                                    "type": dep_type,
                                    "language": language,
                                    "confidence": 0.8
                                })

    def _analyze_urls(self, content: str, dependencies: Dict[str, Any]):
        """Analyze URLs and connection strings."""
        url_patterns = [
            r'https?://([^\s\'"/]+)',
            r'postgresql://[^\s\'"]*',
            r'mysql://[^\s\'"]*',
            r'mongodb://[^\s\'"]*',
            r'redis://[^\s\'"]*',
            r'amqp://[^\s\'"]*',
            r'kafka://[^\s\'"]*'
        ]

        for pattern in url_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            for match in matches:
                if match and len(match) > 3:  # Filter out very short matches
                    service_type = self._classify_url(match)
                    if service_type:
                        dependencies["external_services"].append({
                            "name": match,
                            "type": service_type,
                            "confidence": 0.7
                        })

    def _classify_url(self, url: str) -> Optional[str]:
        """Classify a URL by service type."""
        url_lower = url.lower()

        if any(db in url_lower for db in ["postgres", "mysql", "mongodb", "redis", "sqlite"]):
            return "database"
        elif any(api in url_lower for api in ["api.", ".com", ".org", ".net"]):
            return "api"
        elif any(queue in url_lower for queue in ["rabbitmq", "kafka", "redis"]):
            return "message_queue"
        else:
            return "external_service"

    def _analyze_api_calls(self, content: str, language: str, dependencies: Dict[str, Any]):
        """Analyze API calls and service communications."""
        # Look for HTTP client usage patterns
        api_patterns = {
            "python": [r'requests\.(get|post|put|delete)\(', r'httpx\.(get|post|put|delete)\('],
            "javascript": [r'fetch\(', r'axios\.(get|post|put|delete)\(', r'\.http\.(get|post|put|delete)\('],
            "go": [r'http\.(Get|Post|Put|Delete)\(']
        }

        if language in api_patterns:
            for pattern in api_patterns[language]:
                if re.search(pattern, content, re.IGNORECASE):
                    dependencies["apis"].append({
                        "name": "http_client",
                        "type": "api_client",
                        "language": language,
                        "confidence": 0.8
                    })
                    break

    async def _analyze_config_files(self, repo_path: Path, dependencies: Dict[str, Any]):
        """Analyze configuration files for dependencies."""
        config_files = ["requirements.txt", "Pipfile", "package.json", "composer.json",
                       "pom.xml", "build.gradle", "go.mod", "Cargo.toml"]

        for config_file in config_files:
            config_path = repo_path / config_file
            if config_path.exists():
                try:
                    with open(config_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read().lower()

                    # Check for database dependencies
                    db_keywords = ["psycopg2", "pymysql", "pymongo", "redis", "sqlalchemy"]
                    for db in db_keywords:
                        if db in content:
                            dependencies["databases"].append({
                                "name": db,
                                "type": "database",
                                "source": config_file,
                                "confidence": 0.9
                            })

                    # Check for API client dependencies
                    api_keywords = ["requests", "httpx", "axios", "fetch"]
                    for api in api_keywords:
                        if api in content:
                            dependencies["apis"].append({
                                "name": api,
                                "type": "api_client",
                                "source": config_file,
                                "confidence": 0.9
                            })

                except Exception as e:
                    print(f"Error analyzing {config_file}: {e}")

    async def _analyze_infrastructure_files(self, repo_path: Path, dependencies: Dict[str, Any]):
        """Analyze infrastructure files (Docker, Kubernetes, etc.)."""
        infra_files = ["Dockerfile", "docker-compose.yml", "docker-compose.yaml"]

        for infra_file in infra_files:
            infra_path = repo_path / infra_file
            if infra_path.exists():
                try:
                    with open(infra_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read().lower()

                    # Extract service names from docker-compose
                    if "docker-compose" in infra_file:
                        service_matches = re.findall(r'^(\w+):', content, re.MULTILINE)
                        for service in service_matches:
                            if service not in ["version", "services", "volumes", "networks"]:
                                dependencies["services"].append({
                                    "name": service,
                                    "type": "docker_service",
                                    "source": infra_file,
                                    "confidence": 0.8
                                })

                    # Extract external service dependencies
                    if "postgres" in content or "postgresql" in content:
                        dependencies["databases"].append({
                            "name": "postgresql",
                            "type": "database",
                            "source": infra_file,
                            "confidence": 0.9
                        })

                    if "mysql" in content:
                        dependencies["databases"].append({
                            "name": "mysql",
                            "type": "database",
                            "source": infra_file,
                            "confidence": 0.9
                        })

                    if "redis" in content:
                        dependencies["external_services"].append({
                            "name": "redis",
                            "type": "cache",
                            "source": infra_file,
                            "confidence": 0.9
                        })

                except Exception as e:
                    print(f"Error analyzing {infra_file}: {e}")

    def _consolidate_dependencies(self, dependencies: Dict[str, Any]):
        """Remove duplicates and consolidate dependency information."""
        for dep_type, deps in dependencies.items():
            if dep_type == "all":
                continue

            # Remove duplicates based on name
            seen = set()
            unique_deps = []
            for dep in deps:
                name = dep.get("name", "")
                if name not in seen:
                    seen.add(name)
                    unique_deps.append(dep)

            dependencies[dep_type] = unique_deps

            # Add to "all" list
            dependencies["all"].extend(unique_deps)

    def _build_dependency_graph(self, dependencies: Dict[str, Any]) -> Dict[str, Any]:
        """Build a graph representation of dependencies."""
        nodes = []
        edges = []

        # Create nodes for each dependency
        node_id = 0
        dep_to_id = {}

        for dep_type, deps in dependencies.items():
            if dep_type == "all":
                continue

            for dep in deps:
                dep_name = dep.get("name", "")
                if dep_name not in dep_to_id:
                    dep_to_id[dep_name] = f"dep_{node_id}"
                    nodes.append({
                        "id": f"dep_{node_id}",
                        "label": dep_name,
                        "type": dep.get("type", "unknown"),
                        "language": dep.get("language", "unknown"),
                        "properties": dep
                    })
                    node_id += 1

        # Create edges based on relationships (simplified for now)
        # In a full implementation, this would analyze actual relationships

        return {
            "nodes": nodes,
            "edges": edges,
            "metadata": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "node_types": list(set(node.get("type") for node in nodes))
            }
        }

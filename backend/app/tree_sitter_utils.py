from pathlib import Path
from typing import List, Dict, Any
import tree_sitter
from tree_sitter import Language, Parser
import os

class CodeParser:
    def __init__(self):
        self.parsers = {}
        self._load_languages()

    def _load_languages(self):
        """Load tree-sitter language libraries."""
        # Common languages for code intelligence
        languages = {
            'python': 'python',
            'javascript': 'javascript',
            'typescript': 'typescript',
            'java': 'java',
            'cpp': 'cpp',
            'c': 'c',
            'go': 'go',
            'rust': 'rust',
            'ruby': 'ruby',
            'php': 'php'
        }

        for lang_name, lib_name in languages.items():
            try:
                # In a real implementation, you'd load the actual .so files
                # For now, we'll use a placeholder
                lang = Language(f'/usr/lib/tree-sitter/{lib_name}.so', lang_name)
                parser = Parser()
                parser.set_language(lang)
                self.parsers[lang_name] = parser
            except:
                # Language not available, skip
                continue

    def parse_file(self, file_path: str) -> Dict[str, Any]:
        """
        Parse a code file and return AST information.

        Args:
            file_path: Path to the code file

        Returns:
            Dictionary containing AST data, functions, classes, etc.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Determine language from file extension
        language = self._detect_language(path.suffix)
        if not language or language not in self.parsers:
            return {"error": f"Unsupported language for {path.suffix}"}

        parser = self.parsers[language]

        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                code = f.read()

            tree = parser.parse(bytes(code, 'utf-8'))

            return {
                "language": language,
                "ast": self._extract_ast_info(tree),
                "functions": self._extract_functions(tree, language),
                "classes": self._extract_classes(tree, language),
                "imports": self._extract_imports(tree, language)
            }

        except Exception as e:
            return {"error": f"Failed to parse {file_path}: {str(e)}"}

    def _detect_language(self, extension: str) -> str:
        """Detect programming language from file extension."""
        ext_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.tsx': 'typescript',
            '.java': 'java',
            '.cpp': 'cpp',
            '.cc': 'cpp',
            '.cxx': 'cpp',
            '.c': 'c',
            '.h': 'c',
            '.hpp': 'cpp',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
            '.php': 'php'
        }
        return ext_map.get(extension.lower(), '')

    def _extract_ast_info(self, tree: tree_sitter.Tree) -> Dict[str, Any]:
        """Extract basic AST information."""
        root = tree.root_node
        return {
            "type": root.type,
            "start_byte": root.start_byte,
            "end_byte": root.end_byte,
            "child_count": len(root.children)
        }

    def _extract_functions(self, tree: tree_sitter.Tree, language: str) -> List[Dict[str, Any]]:
        """Extract function definitions from AST."""
        functions = []

        # Language-specific function queries
        queries = {
            'python': '(function_definition name: (identifier) @name)',
            'javascript': '(function_declaration name: (identifier) @name)',
            'typescript': '(function_declaration name: (identifier) @name)',
            'java': '(method_declaration name: (identifier) @name)',
            'cpp': '(function_definition declarator: (function_declarator declarator: (identifier) @name))',
            'go': '(function_declaration name: (identifier) @name)',
            'rust': '(function_item name: (identifier) @name)'
        }

        query_str = queries.get(language)
        if not query_str:
            return functions

        try:
            query = tree_sitter.Query(query_str, tree.language)
            captures = query.captures(tree.root_node)

            for capture in captures:
                if capture[1] == 'name':
                    functions.append({
                        "name": capture[0].text.decode('utf-8'),
                        "start_line": capture[0].start_point[0],
                        "end_line": capture[0].end_point[0]
                    })
        except:
            pass

        return functions

    def _extract_classes(self, tree: tree_sitter.Tree, language: str) -> List[Dict[str, Any]]:
        """Extract class definitions from AST."""
        classes = []

        # Language-specific class queries
        queries = {
            'python': '(class_definition name: (identifier) @name)',
            'javascript': '(class_declaration name: (identifier) @name)',
            'typescript': '(class_declaration name: (identifier) @name)',
            'java': '(class_declaration name: (identifier) @name)',
            'cpp': '(class_specifier name: (type_identifier) @name)',
            'go': '(type_declaration name: (type_identifier) @name)',
            'rust': '(struct_item name: (type_identifier) @name)'
        }

        query_str = queries.get(language)
        if not query_str:
            return classes

        try:
            query = tree_sitter.Query(query_str, tree.language)
            captures = query.captures(tree.root_node)

            for capture in captures:
                if capture[1] == 'name':
                    classes.append({
                        "name": capture[0].text.decode('utf-8'),
                        "start_line": capture[0].start_point[0],
                        "end_line": capture[0].end_point[0]
                    })
        except:
            pass

        return classes

    def _extract_imports(self, tree: tree_sitter.Tree, language: str) -> List[Dict[str, Any]]:
        """Extract import statements from AST."""
        imports = []

        # Language-specific import queries
        queries = {
            'python': '(import_statement name: (dotted_name) @name)',
            'javascript': '(import_statement source: (string) @name)',
            'typescript': '(import_statement source: (string) @name)',
            'java': '(import_declaration (scoped_identifier) @name)',
            'cpp': '(preproc_include path: (string_literal) @name)',
            'go': '(import_declaration (import_spec path: (interpreted_string_literal) @name))',
            'rust': '(use_declaration argument: (scoped_use_list) @name)'
        }

        query_str = queries.get(language)
        if not query_str:
            return imports

        try:
            query = tree_sitter.Query(query_str, tree.language)
            captures = query.captures(tree.root_node)

            for capture in captures:
                if capture[1] == 'name':
                    imports.append({
                        "module": capture[0].text.decode('utf-8').strip('"\''),                        "start_line": capture[0].start_point[0]
                    })
        except:
            pass

        return imports

    def parse_directory(self, dir_path: str) -> Dict[str, Any]:
        """
        Parse all code files in a directory recursively.

        Args:
            dir_path: Path to directory containing code files

        Returns:
            Dictionary with file-by-file parsing results
        """
        results = {}
        path = Path(dir_path)

        # Supported file extensions
        extensions = {'.py', '.js', '.ts', '.tsx', '.java', '.cpp', '.c', '.go', '.rs', '.rb', '.php'}

        for file_path in path.rglob('*'):
            if file_path.is_file() and file_path.suffix.lower() in extensions:
                try:
                    results[str(file_path)] = self.parse_file(str(file_path))
                except Exception as e:
                    results[str(file_path)] = {"error": str(e)}

        return results

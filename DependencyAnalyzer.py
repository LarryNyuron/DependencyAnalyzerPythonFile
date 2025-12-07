import ast
import sys
import os
from typing import Dict, List, Set, Optional
import pkgutil

class DependencyAnalyzer(ast.NodeVisitor):
    def __init__(self):
        self.dependencies = {}  # Объект -> зависимости
        self.descriptions = {}  # Объект -> описание
        self.current_scope = []  # Текущий контекст (для вложенных объектов)
        self.imports = {}  # Импортированные модули/объекты
        self.aliases = {}  # Алиасы импортов
        self.variables = set()  # Все переменные
        self.functions = set()  # Все функции
        self.classes = set()  # Все классы
        
    def visit_Module(self, node):
        """Обработка модуля"""
        module_name = "__main__"
        self.dependencies[module_name] = set()
        self.descriptions[module_name] = "Главный модуль"
        self.current_scope.append(module_name)
        self.generic_visit(node)
        self.current_scope.pop()
        
    def visit_Import(self, node):
        """Обработка импортов"""
        for alias in node.names:
            name = alias.name
            asname = alias.asname or name.split('.')[-1]
            self.aliases[asname] = name
            self.imports[asname] = name
            self.dependencies.setdefault("__main__", set()).add(name)
            self.descriptions[name] = f"Импорт модуля: {name}"
        self.generic_visit(node)
        
    def visit_ImportFrom(self, node):
        """Обработка импортов from ... import ..."""
        module = node.module or ""
        for alias in node.names:
            name = alias.name
            asname = alias.asname or name
            full_name = f"{module}.{name}" if module else name
            self.aliases[asname] = full_name
            self.imports[asname] = full_name
            self.dependencies.setdefault("__main__", set()).add(full_name)
            self.descriptions[full_name] = f"Импорт: {full_name}"
        self.generic_visit(node)
        
    def visit_FunctionDef(self, node):
        """Обработка определений функций"""
        func_name = node.name
        full_name = self._get_full_name(func_name)
        self.functions.add(full_name)
        
        # Получаем docstring
        docstring = ast.get_docstring(node)
        if docstring:
            description = docstring.split('\n')[0].strip()
        else:
            description = "Функция без описания"
        
        self.descriptions[full_name] = f"Функция: {func_name}\n{description[:100]}"
        self.dependencies[full_name] = set()
        
        # Анализируем зависимости внутри функции
        self.current_scope.append(full_name)
        
        # Собираем все имена из аргументов
        for arg in node.args.args:
            arg_name = arg.arg
            self._add_variable_dependency(arg_name)
        
        # Анализируем тело функции
        for item in node.body:
            self.visit(item)
            
        self.current_scope.pop()
        
        # Добавляем зависимость от родительского контекста
        if self.current_scope:
            parent = self.current_scope[-1]
            self.dependencies[parent].add(full_name)
            
    def visit_AsyncFunctionDef(self, node):
        """Обработка асинхронных функций"""
        self.visit_FunctionDef(node)
        
    def visit_ClassDef(self, node):
        """Обработка определений классов"""
        class_name = node.name
        full_name = self._get_full_name(class_name)
        self.classes.add(full_name)
        
        # Получаем docstring
        docstring = ast.get_docstring(node)
        if docstring:
            description = docstring.split('\n')[0].strip()
        else:
            description = "Класс без описания"
        
        self.descriptions[full_name] = f"Класс: {class_name}\n{description[:100]}"
        self.dependencies[full_name] = set()
        
        # Анализируем содержимое класса
        self.current_scope.append(full_name)
        for item in node.body:
            self.visit(item)
        self.current_scope.pop()
        
        # Добавляем зависимость от родительского контекста
        if self.current_scope:
            parent = self.current_scope[-1]
            self.dependencies[parent].add(full_name)
        
    def visit_Assign(self, node):
        """Обработка присваивания"""
        # Анализируем значение
        if isinstance(node.value, ast.Call):
            self._analyze_call(node.value)
        elif isinstance(node.value, ast.Name):
            self._add_dependency(node.value.id)
        
        # Анализируем цели
        for target in node.targets:
            if isinstance(target, ast.Name):
                var_name = target.id
                full_name = self._get_full_name(var_name)
                self.variables.add(full_name)
                self.descriptions[full_name] = f"Переменная: {var_name}"
                self.dependencies[full_name] = set()
                
                # Добавляем зависимость от родительского контекста
                if self.current_scope:
                    parent = self.current_scope[-1]
                    self.dependencies[parent].add(full_name)
                    
    def visit_Call(self, node):
        """Обработка вызовов функций"""
        self._analyze_call(node)
        self.generic_visit(node)
        
    def visit_Name(self, node):
        """Обработка имен"""
        # Если имя используется в каком-то контексте (не в присваивании)
        if isinstance(node.ctx, (ast.Load, ast.Del)):
            self._add_dependency(node.id)
            
    def _analyze_call(self, node):
        """Анализ вызова функции"""
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
            self._add_dependency(func_name)
        elif isinstance(node.func, ast.Attribute):
            # Для атрибутов берем только последнюю часть
            parts = []
            n = node.func
            while isinstance(n, ast.Attribute):
                parts.append(n.attr)
                n = n.value
            if isinstance(n, ast.Name):
                parts.append(n.id)
            full_name = '.'.join(reversed(parts))
            self._add_dependency(full_name)
    
    def _add_dependency(self, name):
        """Добавление зависимости для текущего контекста"""
        if self.current_scope:
            current = self.current_scope[-1]
            # Пробуем разрешить алиасы
            resolved_name = self.aliases.get(name, name)
            if resolved_name != current:  # Не добавляем зависимость от самого себя
                self.dependencies[current].add(resolved_name)
    
    def _add_variable_dependency(self, name):
        """Добавление переменной как зависимости"""
        full_name = self._get_full_name(name)
        self.variables.add(full_name)
        self.descriptions[full_name] = f"Локальная переменная: {name}"
        self.dependencies[full_name] = set()
        
        if self.current_scope:
            parent = self.current_scope[-1]
            self.dependencies[parent].add(full_name)
    
    def _get_full_name(self, name):
        """Получение полного имени с учетом контекста"""
        if self.current_scope:
            return f"{self.current_scope[-1]}.{name}"
        return name

def create_text_output(analyzer: DependencyAnalyzer, filename: str):
    """Создание текстового представления графа"""
    output = []
    output.append("=" * 80)
    output.append(f"АНАЛИЗ ЗАВИСИМОСТЕЙ ФАЙЛА: {filename}")
    output.append("=" * 80)
    
    # Группируем объекты по типам
    output.append("\n📦 ИМПОРТИРОВАННЫЕ МОДУЛИ:")
    imports = [obj for obj in analyzer.descriptions if obj not in analyzer.functions and 
               obj not in analyzer.classes and obj not in analyzer.variables and obj != "__main__"]
    for imp in sorted(imports):
        output.append(f"  • {imp} - {analyzer.descriptions.get(imp, 'Нет описания')}")
    
    output.append("\n🏗️  КЛАССЫ:")
    for cls in sorted(analyzer.classes):
        output.append(f"  • {cls}")
        if cls in analyzer.descriptions:
            desc = analyzer.descriptions[cls]
            if len(desc) > 80:
                desc = desc[:77] + "..."
            output.append(f"    📝 {desc}")
        if cls in analyzer.dependencies and analyzer.dependencies[cls]:
            deps = sorted(analyzer.dependencies[cls])
            output.append(f"    📎 Зависит от: {', '.join(deps)}")
    
    output.append("\n🔧 ФУНКЦИИ:")
    for func in sorted(analyzer.functions):
        output.append(f"  • {func}")
        if func in analyzer.descriptions:
            desc = analyzer.descriptions[func]
            if len(desc) > 80:
                desc = desc[:77] + "..."
            output.append(f"    📝 {desc}")
        if func in analyzer.dependencies and analyzer.dependencies[func]:
            deps = sorted(analyzer.dependencies[func])
            output.append(f"    📎 Зависит от: {', '.join(deps)}")
    
    output.append("\n📊 ПЕРЕМЕННЫЕ:")
    for var in sorted(analyzer.variables):
        if var not in analyzer.functions and var not in analyzer.classes:
            output.append(f"  • {var}")
            if var in analyzer.descriptions:
                output.append(f"    📝 {analyzer.descriptions[var]}")
    
    output.append("\n🔄 ОБЩИЕ ЗАВИСИМОСТИ МОДУЛЯ:")
    if "__main__" in analyzer.dependencies and analyzer.dependencies["__main__"]:
        deps = sorted(analyzer.dependencies["__main__"])
        output.append(f"  Модуль зависит от: {', '.join(deps)}")
    
    # Создаем DOT формат для ручного преобразования
    output.append("\n" + "=" * 80)
    output.append("DOT ФОРМАТ ДЛЯ РУЧНОЙ ВИЗУАЛИЗАЦИИ:")
    output.append("=" * 80)
    output.append('\n```dot')
    output.append('digraph dependencies {')
    output.append('  rankdir=TB;')
    output.append('  node [shape=box, style=filled];')
    
    # Цвета для разных типов объектов
    output.append('  // Цвета узлов')
    output.append('  __main__ [fillcolor=lightblue, label="__main__\\nГлавный модуль"];')
    
    for node, deps in analyzer.dependencies.items():
        if node != "__main__":
            desc = analyzer.descriptions.get(node, "Без описания")
            label = f'{node}\\n{desc[:30].replace("\\n", " ")}...' if len(desc) > 30 else f'{node}\\n{desc}'
            
            if node in analyzer.classes:
                output.append(f'  "{node}" [fillcolor=lightgreen, label="{label}"];')
            elif node in analyzer.functions:
                output.append(f'  "{node}" [fillcolor=lightyellow, label="{label}"];')
            elif node in analyzer.variables:
                output.append(f'  "{node}" [fillcolor=pink, label="{label}"];')
            else:
                output.append(f'  "{node}" [fillcolor=orange, label="{label}"];')
    
    # Ребра зависимостей
    output.append('\n  // Зависимости')
    for source, targets in analyzer.dependencies.items():
        for target in targets:
            if source != target:
                output.append(f'  "{source}" -> "{target}";')
    
    output.append('}')
    output.append('```')
    
    return '\n'.join(output)

def create_mermaid_output(analyzer: DependencyAnalyzer, filename: str):
    """Создание Mermaid.js диаграммы (альтернатива Graphviz)"""
    output = []
    output.append("```mermaid")
    output.append("graph TD")
    
    # Стили для разных типов объектов
    for node, deps in analyzer.dependencies.items():
        desc = analyzer.descriptions.get(node, "Без описания")
        short_desc = desc.split('\n')[0][:30]
        
        # Создаем безопасный идентификатор
        node_id = node.replace(".", "_").replace("-", "_").replace(" ", "_")
        label = f'{node}<br/>{short_desc}'
        
        if node == "__main__":
            output.append(f'    {node_id}["{label}"]:::module')
        elif node in analyzer.classes:
            output.append(f'    {node_id}["{label}"]:::class')
        elif node in analyzer.functions:
            output.append(f'    {node_id}["{label}"]:::function')
        elif node in analyzer.variables:
            output.append(f'    {node_id}["{label}"]:::variable')
        else:
            output.append(f'    {node_id}["{label}"]:::import')
    
    # Добавляем пустую строку перед зависимостями
    output.append("")
    
    # Зависимости
    for source, targets in analyzer.dependencies.items():
        for target in targets:
            if source != target:
                source_id = source.replace(".", "_").replace("-", "_").replace(" ", "_")
                target_id = target.replace(".", "_").replace("-", "_").replace(" ", "_")
                output.append(f'    {source_id} --> {target_id}')
    
    # Добавляем пустую строку перед стилями
    output.append("")
    
    # Стили
    output.append("    classDef module fill:#cde4ff,stroke:#333,stroke-width:2px")
    output.append("    classDef class fill:#d4edda,stroke:#333,stroke-width:1px")
    output.append("    classDef function fill:#fff3cd,stroke:#333,stroke-width:1px")
    output.append("    classDef variable fill:#f8d7da,stroke:#333,stroke-width:1px")
    output.append("    classDef import fill:#e2e3e5,stroke:#333,stroke-width:1px")
    
    output.append("```")
    return '\n'.join(output)
    
def analyze_file(filename: str):
    """Анализ Python файла"""
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            content = f.read()
        
        tree = ast.parse(content)
        analyzer = DependencyAnalyzer()
        analyzer.visit(tree)
        
        # Создаем текстовый вывод
        text_output = create_text_output(analyzer, filename)
        
        # Создаем Mermaid вывод
        mermaid_output = create_mermaid_output(analyzer, filename)
        
        # Сохраняем в файл
        base_name = os.path.splitext(filename)[0]
        output_file = f"{base_name}_dependencies.txt"
        mermaid_file = f"{base_name}_dependencies.mmd"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(text_output)
        
        with open(mermaid_file, 'w', encoding='utf-8') as f:
            f.write(mermaid_output)
        
        # Выводим результат в консоль
        print(text_output)
        print("\n" + "=" * 80)
        print("📁 РЕЗУЛЬТАТЫ СОХРАНЕНЫ:")
        print("=" * 80)
        print(f"1. Текстовый анализ: {output_file}")
        print(f"2. Mermaid диаграмма: {mermaid_file}")
        print("\n📊 ДЛЯ ВИЗУАЛИЗАЦИИ Mermaid диаграммы:")
        print("   - Скопируйте содержимое .mmd файла на https://mermaid.live")
        print("   - Или установите Mermaid в VS Code/Obsidian")
        print("\n🔄 АЛЬТЕРНАТИВА Graphviz:")
        print("   - Установите Graphviz из https://graphviz.org/download/")
        print("   - Добавьте в PATH: C:\\Program Files\\Graphviz\\bin (Windows)")
        print("   - Или используйте: sudo apt install graphviz (Linux)")
        
    except FileNotFoundError:
        print(f"❌ Файл {filename} не найден!")
    except SyntaxError as e:
        print(f"❌ Синтаксическая ошибка в файле: {e}")
    except Exception as e:
        print(f"❌ Ошибка при анализе: {e}")
        import traceback
        traceback.print_exc()

def check_graphviz():
    """Проверка доступности Graphviz"""
    try:
        # Пробуем импортировать graphviz
        import graphviz
        print("✅ Python пакет graphviz установлен")
        
        # Пробуем найти dot в системе
        import subprocess
        try:
            subprocess.run(['dot', '-V'], capture_output=True, check=True)
            print("✅ Graphviz (dot) найден в системе")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ Graphviz (dot) не найден в PATH")
            print("   Установите Graphviz с https://graphviz.org/download/")
            print("   И добавьте в PATH (обычно C:\\Program Files\\Graphviz\\bin\\ на Windows)")
            return False
    except ImportError:
        print("❌ Python пакет graphviz не установлен")
        print("   Установите: pip install graphviz")
        return False

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("📌 ИСПОЛЬЗОВАНИЕ: python dependency_analyzer.py <python_file.py>")
        print("📌 ПРИМЕР: python dependency_analyzer.py example.py")
        sys.exit(1)
    
    filename = sys.argv[1]
    if not os.path.exists(filename):
        print(f"❌ Файл {filename} не найден!")
        sys.exit(1)
    
    if not filename.endswith('.py'):
        print("⚠️  Рекомендуется использовать файлы с расширением .py")
    
    print("🔍 Проверка зависимостей...")
    graphviz_available = check_graphviz()
    
    if not graphviz_available:
        print("\n📝 Буду использоваться текстовый вывод и Mermaid.js")
    
    print(f"\n📂 Анализ файла: {filename}")
    print("=" * 60)
    
    analyze_file(filename)
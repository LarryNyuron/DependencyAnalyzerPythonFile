"""
Пример модуля для анализа зависимостей
"""

import os
import sys
from collections import defaultdict

# Глобальная переменная
GLOBAL_CONSTANT = 100

def calculate_sum(a, b):
    """Функция для вычисления суммы"""
    return a + b + GLOBAL_CONSTANT

class DataProcessor:
    """Класс для обработки данных"""
    
    def __init__(self, data):
        self.data = data
    
    def process(self):
        """Обработка данных"""
        result = []
        for item in self.data:
            processed = calculate_sum(item, 1)
            result.append(processed)
        return result

def main():
    """Главная функция"""
    data = [1, 2, 3, 4, 5]
    processor = DataProcessor(data)
    results = processor.process()
    print(f"Results: {results}")

if __name__ == "__main__":
    main()
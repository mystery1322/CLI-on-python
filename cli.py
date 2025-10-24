import argparse
import os
import sys

def validate_package_name(name):
    if not name.isidentifier():
        raise argparse.ArgumentTypeError(f"Недопустимое имя пакета: {name}")
    return name

def validate_version(version):
    parts = version.split('.')
    if not all(p.isdigit() for p in parts):
        raise argparse.ArgumentTypeError(f"Недопустимая версия: {version}")
    return version

def validate_repo_path(path):
    if not os.path.exists(path):
        raise argparse.ArgumentTypeError(f"Файл или директория не существует: {path}")
    return path

def main():
    parser = argparse.ArgumentParser(
        description="Минимальный инструмент визуализации графа зависимостей для пакета"
    )

    # Настраиваемые параметры
    parser.add_argument("--package", "-p", required=True, type=validate_package_name,
                        help="Имя анализируемого пакета")
    parser.add_argument("--repo", "-r", required=True, type=str,
                        help="URL репозитория или путь к файлу тестового репозитория")
    parser.add_argument("--test-mode", "-t", action="store_true",
                        help="Режим работы с тестовым репозиторием")
    parser.add_argument("--version", "-v", required=True, type=validate_version,
                        help="Версия пакета (например, 1.0.0)")

    # Парсим аргументы
    try:
        args = parser.parse_args()
        # Если репозиторий это локальный путь, проверяем его существование
        if not args.repo.startswith("http"):
            validate_repo_path(args.repo)
    except argparse.ArgumentError as e:
        print(f"Ошибка аргумента: {e}", file=sys.stderr)
        sys.exit(1)
    except argparse.ArgumentTypeError as e:
        print(f"Ошибка типа: {e}", file=sys.stderr)
        sys.exit(1)

    # Выводим параметры в формате ключ-значение
    print("Параметры запуска:")
    print(f"package: {args.package}")
    print(f"repo: {args.repo}")
    print(f"test_mode: {args.test_mode}")
    print(f"version: {args.version}")

if __name__ == "__main__":
    main()

#python cli.py --package mypkg --repo ./test_repo --version 1.0.0
#python cli.py --package mypkg --repo http://example.com/repo --version 1.0.0 --test-mode

#python cli.py --package 123mypkg --repo ./test_repo --version 1.2.3
#python cli.py --package mypkg --repo ./test_repo --version 1.2.a
#python cli.py --package mypkg --repo ./nonexistent_repo --version 1.0.0
#python cli.py --package mypkg --version 1.0.0


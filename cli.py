import argparse
import sys
import urllib.request
import urllib.error
import re
from typing import Tuple, List, Dict

def validate_coordinate(coord: str) -> Tuple[str, str]:
    """
    Валидирует координату в виде "groupId:artifactId" и возвращает (groupId, artifactId).
    Бросает argparse.ArgumentTypeError при неправильном формате.
    """
    if ':' not in coord:
        raise argparse.ArgumentTypeError("Координата должна быть в формате groupId:artifactId")
    group, artifact = coord.split(':', 1)
    if not group or not artifact:
        raise argparse.ArgumentTypeError("Пустой groupId или artifactId в координате")
    return group, artifact


def construct_pom_path(repo: str, group: str, artifact: str, version: str) -> str:
    """
    Конструирует URL до POM файла и возвращает полный URL (строка).
    Поддерживаются только HTTP/HTTPS репозитории.
    Если repo не начинается с http:// или https://,
    выбрасывается ValueError.
    """
    if not (repo.startswith("http://") or repo.startswith("https://")):
        # Мы поддерживаем только HTTP/HTTPS, локальные пути и file:// удалены по требованию.
        raise ValueError("Поддерживаются только HTTP/HTTPS репозитории (например https://repo1.maven.org/maven2)")

    base = repo.rstrip('/')  # убираем завершающий слэш, если есть
    group_path = group.replace('.', '/')
    filename = f"{artifact}-{version}.pom"
    full = f"{base}/{group_path}/{artifact}/{version}/{filename}"
    return full


def fetch_pom_http(url: str, timeout: int = 10) -> bytes:
    """
    Загружает POM по HTTP/HTTPS и возвращает байты содержимого.
    Бросает RuntimeError при ошибках (HTTP, URL, другие).
    """
    try:
        # urlopen поддерживает и http и https
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            if code != 200:
                raise RuntimeError(f"HTTP ответ: {code}")
            return resp.read()
    except urllib.error.HTTPError as e:
        # более явная ошибка при 404
        raise RuntimeError(f"HTTPError при загрузке POM: {e.code} {getattr(e, 'reason', '')}")
    except urllib.error.URLError as e:
        # ошибки имени хоста, таймаута и т.п.
        raise RuntimeError(f"URLError при загрузке POM: {getattr(e, 'reason', e)}")
    except Exception as e:
        # любое другое исключение — тоже преобразуем в RuntimeError
        raise RuntimeError(f"Ошибка при загрузке POM по URL: {e}")


def strip_xml_namespace(xml_bytes: bytes) -> str:
    """
    Убирает пространства имен и префиксы из XML-строки для упрощённого парсинга
    с помощью xml.etree.ElementTree (простая эвристика, не универсальна).
      - удаление префиксов у тегов (например <ns:project -> <project),
      - удаление префиксов у атрибутов (ns:attr -> attr),
      - удаление xmlns и xmlns:prefix="..." деклараций.
    """
    s = xml_bytes.decode('utf-8', errors='replace')
    # Удаляем префиксы у тегов: <ns:tag -> <tag и </ns:tag -> </tag
    s = re.sub(r'<(/?)[A-Za-z0-9_\-\.]+:', r'<\1', s)
    # Удаляем префиксы у атрибутов: ' ns:attr=' -> ' attr='
    s = re.sub(r'([ \t\r\n])([A-Za-z0-9_\-\.]+):([A-Za-z0-9_\-\.]+)=', r'\1\3=', s)
    # Удаляем декларации xmlns и xmlns:prefix="..."
    s = re.sub(r'\sxmlns(:\w+)?="[^"]+"', '', s)
    return s


def parse_pom_dependencies(pom_bytes: bytes) -> List[Dict[str, str]]:
    """
    Разбирает POM (байты) и возвращает список прямых зависимостей.
    Каждая зависимость — dict с ключами: groupId, artifactId, version, scope, optional.
    Если парсинг не удался — бросает RuntimeError с описанием.
    """
    try:
        xml_str = strip_xml_namespace(pom_bytes)
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml_str)
    except Exception as e:
        # ловим ET.ParseError и другие возможные исключения
        raise RuntimeError(f"Ошибка парсинга POM XML: {e}")

    deps: List[Dict[str, str]] = []
    # Ищем все dependency внутри секции dependencies (всех вложенных)
    for dep in root.findall(".//dependencies/dependency"):
        g = (dep.findtext("groupId") or "").strip()
        a = (dep.findtext("artifactId") or "").strip()
        v = (dep.findtext("version") or "").strip()
        s = (dep.findtext("scope") or "").strip()
        opt = (dep.findtext("optional") or "").strip()
        # пропускаем неверно заданные зависимости без groupId или artifactId
        if not g or not a:
            continue
        deps.append({"groupId": g, "artifactId": a, "version": v, "scope": s, "optional": opt})
    return deps


def format_dependency(dep: Dict[str, str]) -> str:
    """
    Форматирует одну зависимость в человекочитаемую строку:
      groupId:artifactId:version [scope=... optional=...]
    Если версии нет — показываем :<no-version>
    """
    coord = f"{dep['groupId']}:{dep['artifactId']}"
    coord += f":{dep['version']}" if dep['version'] else ":<no-version>"
    extras = []
    if dep.get("scope"):
        extras.append(f"scope={dep['scope']}")
    if dep.get("optional"):
        extras.append(f"optional={dep['optional']}")
    if extras:
        return f"{coord} [{' '.join(extras)}]"
    return coord


def main():
    """
      1) парсим аргументы командной строки,
      2) по координате и URL репозитория строим URL до POM,
      3) скачиваем POM по HTTP,
      4) парсим прямые зависимости и выводим их.
    """
    parser = argparse.ArgumentParser(
        description="Этап 2: извлечение прямых зависимостей Maven-пакета (HTTP/HTTPS только)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--coordinate", "-c", type=str,
                       help="Координата в формате groupId:artifactId (например 'org.apache.commons:commons-lang3')")
    group.add_argument("--group-artifact", nargs=2, metavar=("GROUP", "ARTIFACT"),
                       help="Указать отдельно groupId и artifactId")

    parser.add_argument("--repo", "-r", required=True, type=str,
                        help="URL базового Maven-репозитория (только http:// или https://), "
                             "например https://repo1.maven.org/maven2")
    parser.add_argument("--version", "-v", required=True, type=str,
                        help="Версия пакета (например 3.12.0)")
    args = parser.parse_args()

    # Валидация координат
    try:
        if args.coordinate:
            groupId, artifactId = validate_coordinate(args.coordinate)
        else:
            groupId, artifactId = args.group_artifact[0], args.group_artifact[1]
            if not groupId or not artifactId:
                raise argparse.ArgumentTypeError("groupId или artifactId пустые")
    except argparse.ArgumentTypeError as e:
        print(f"Ошибка координаты: {e}", file=sys.stderr)
        sys.exit(1)

    # Построение URL до POM (теперь только HTTP/HTTPS)
    try:
        full_url = construct_pom_path(args.repo, groupId, artifactId, args.version)
    except Exception as e:
        print(f"Ошибка построения URL к POM: {e}", file=sys.stderr)
        sys.exit(1)

    print("Ищу POM:", full_url)

    # Скачиваем POM по HTTP/HTTPS
    try:
        pom_bytes = fetch_pom_http(full_url)
    except RuntimeError as e:
        print(f"Ошибка при получении POM: {e}", file=sys.stderr)
        sys.exit(1)

    # Парсим прямые зависимости из POM
    try:
        deps = parse_pom_dependencies(pom_bytes)
    except RuntimeError as e:
        print(f"Ошибка при разборе POM: {e}", file=sys.stderr)
        sys.exit(1)

    print()
    print("Прямые зависимости пакета:")

    if not deps:
        print("(Не найдено прямых зависимостей в POM)")
        sys.exit(0)

    for i, d in enumerate(deps, 1):
        print(f"{i}. {format_dependency(d)}")


if __name__ == "__main__":
    main()

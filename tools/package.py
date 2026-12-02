"""Сборка комплекта сдачи без окружения, записей урока и временных файлов."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ['pdf_generator.py', 'requirements.txt', 'requirements-dev.txt', '.gitignore', '.gitattributes',
         'README.md', 'PROMPT.md', 'CHECKLIST.md', 'OFFER.md', 'SUBMISSION.md',
         'VERIFICATION.md', 'output/.gitkeep', 'tools/package.py']
FOLDERS = ['data', 'templates', 'assets', 'examples', 'tests']


def build() -> Path:
    paths = [ROOT / f for f in FILES]
    for folder in FOLDERS:
        paths.extend(p for p in (ROOT / folder).rglob('*')
                     if p.is_file() and '__pycache__' not in p.parts)
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f'Отсутствует файл комплекта сдачи: {path}')
    destination = ROOT / 'dist/pdf-check-maker-homework.zip'
    destination.parent.mkdir(exist_ok=True)
    with ZipFile(destination, 'w', compression=ZIP_DEFLATED) as archive:
        for path in sorted(paths):
            archive.write(path, path.relative_to(ROOT).as_posix())
    return destination


if __name__ == '__main__':
    print(build())

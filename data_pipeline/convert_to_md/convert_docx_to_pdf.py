import argparse
import shutil
import subprocess
from pathlib import Path
from typing import Iterable


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data_pipeline" / "data"
DEFAULT_SOURCE_DIR = DATA_DIR / "source_docs"
DEFAULT_OUTPUT_DIR = DATA_DIR / "raw"


def find_libreoffice() -> str:
    executable = shutil.which("soffice") or shutil.which("libreoffice")
    if executable:
        return executable

    windows_default = Path(r"C:\Program Files\LibreOffice\program\soffice.exe")
    if windows_default.exists():
        return str(windows_default)

    raise RuntimeError("Không tìm thấy LibreOffice/soffice. Hãy cài LibreOffice hoặc thêm soffice vào PATH.")


def iter_word_files(source_dir: Path) -> Iterable[Path]:
    yield from sorted(source_dir.glob("*.doc"))
    yield from sorted(source_dir.glob("*.docx"))


def convert_word_to_pdf(source_dir: Path, output_dir: Path) -> int:
    if not source_dir.exists():
        print(f"Không tìm thấy thư mục Word: {source_dir}")
        return 0

    files = list(iter_word_files(source_dir))
    if not files:
        print(f"Không tìm thấy file .doc/.docx trong: {source_dir}")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)
    libreoffice = find_libreoffice()
    converted = 0

    print(f"Tìm thấy {len(files)} file Word. Xuất PDF vào: {output_dir}")
    for file_path in files:
        command = [
            libreoffice,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(file_path),
        ]
        try:
            print(f"[convert-doc] {file_path.name}")
            subprocess.run(command, check=True)
            converted += 1
        except Exception as exc:
            print(f"  Lỗi khi chuyển đổi {file_path.name}: {exc}")

    print(f"Hoàn tất: {converted}/{len(files)} file")
    return converted


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert legal .doc/.docx files to PDF.")
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    convert_word_to_pdf(args.source_dir, args.output_dir)


if __name__ == "__main__":
    main()

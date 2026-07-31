"""PDF 路由决策测试：ImportRouter + BatchImporter 的 PDF 引擎选择。"""

from pathlib import Path

import pytest

from knowledge_base.importers.batch import BatchImporter
from knowledge_base.importers.router import ImportRouter


# ---------------------------------------------------------------------------
# 测试辅助：生成真实 PDF
# ---------------------------------------------------------------------------


def _make_pdf(path: Path, text: str) -> Path:
    """用 PyMuPDF 生成一个包含指定文本的 PDF。"""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def simple_pdf(tmp_path: Path) -> Path:
    """无学术信号的普通 PDF → 应路由到 pymupdf。"""
    return _make_pdf(tmp_path / "simple.pdf", "hello world, this is a plain document")


@pytest.fixture
def academic_pdf(tmp_path: Path) -> Path:
    """含引用标记 + 学术关键词的 PDF → 应路由到 mineru。"""
    text = (
        "Abstract Introduction Method Conclusion References "
        "[1] [2] [3] This work is evaluated in the experiment section."
    )
    return _make_pdf(tmp_path / "academic.pdf", text)


# ---------------------------------------------------------------------------
# ImportRouter.route() 决策
# ---------------------------------------------------------------------------


class TestRoute:
    def test_engine_override_mineru(self, simple_pdf: Path) -> None:
        router = ImportRouter({})
        assert router.route(simple_pdf, engine_override="mineru") == "mineru"

    def test_engine_override_pymupdf(self, academic_pdf: Path) -> None:
        router = ImportRouter({})
        assert router.route(academic_pdf, engine_override="pymupdf") == "pymupdf"

    def test_engine_override_beats_config(self, simple_pdf: Path) -> None:
        config = {"pdf": {"routing": {"engine": "mineru"}}}
        router = ImportRouter(config)
        assert router.route(simple_pdf, engine_override="pymupdf") == "pymupdf"

    def test_engine_override_invalid(self, simple_pdf: Path) -> None:
        router = ImportRouter({})
        with pytest.raises(ValueError, match="未知 PDF 引擎"):
            router.route(simple_pdf, engine_override="unknown")

    def test_config_engine(self, simple_pdf: Path) -> None:
        router = ImportRouter({"pdf": {"routing": {"engine": "mineru"}}})
        assert router.route(simple_pdf) == "mineru"

    def test_config_engine_invalid(self, simple_pdf: Path) -> None:
        router = ImportRouter({"pdf": {"routing": {"engine": "foo"}}})
        with pytest.raises(ValueError, match="未知 PDF 引擎"):
            router.route(simple_pdf)

    def test_auto_classify_simple_doc(self, simple_pdf: Path) -> None:
        router = ImportRouter({})
        assert router.route(simple_pdf) == "pymupdf"

    def test_auto_classify_academic_doc(self, academic_pdf: Path) -> None:
        router = ImportRouter({})
        assert router.route(academic_pdf) == "mineru"

    def test_auto_disabled_falls_back_to_pymupdf(self, academic_pdf: Path) -> None:
        router = ImportRouter({"pdf": {"routing": {"auto": False}}})
        assert router.route(academic_pdf) == "pymupdf"


# ---------------------------------------------------------------------------
# BatchImporter.import_file() 接入路由
# ---------------------------------------------------------------------------


class TestBatchImportPdf:
    def test_pdf_default_routes_to_pymupdf(self, tmp_path: Path, simple_pdf: Path) -> None:
        importer = BatchImporter(output_dir=tmp_path / "out")
        result = importer.import_file(simple_pdf)
        assert result["status"] == "ok"
        md = (tmp_path / "out" / "simple.md").read_text(encoding="utf-8")
        assert "converter: pymupdf" in md

    def test_pdf_engine_override_mineru(self, tmp_path: Path, simple_pdf: Path) -> None:
        # 无 mineru 配置 → 走到 MinerUImporter 后应报"未配置"错误，
        # 证明 engine 参数真正生效（不再是静默忽略）。
        importer = BatchImporter(output_dir=tmp_path / "out")
        result = importer.import_file(simple_pdf, engine="mineru")
        assert result["status"] == "error"
        assert "MinerU API 未配置" in (result["error"] or "")

    def test_engine_override_beats_config(self, tmp_path: Path, simple_pdf: Path) -> None:
        config = {"pdf": {"routing": {"engine": "mineru"}}}
        importer = BatchImporter(output_dir=tmp_path / "out", config=config)
        result = importer.import_file(simple_pdf, engine="pymupdf")
        assert result["status"] == "ok"
        md = (tmp_path / "out" / "simple.md").read_text(encoding="utf-8")
        assert "converter: pymupdf" in md

    def test_non_pdf_unaffected(self, tmp_path: Path) -> None:
        txt = tmp_path / "notes.txt"
        txt.write_text("plain text notes", encoding="utf-8")
        importer = BatchImporter(output_dir=tmp_path / "out")
        result = importer.import_file(txt)
        assert result["status"] == "ok"
        md = (tmp_path / "out" / "notes.md").read_text(encoding="utf-8")
        assert "converter: txt" in md

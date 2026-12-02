import base64
from pathlib import Path
from unittest.mock import Mock

import pytest

from iXBRLViewerPlugin import generateViewer
from iXBRLViewerPlugin.constants import ERROR_MESSAGE_CODE, EXCEPTION_MESSAGE_CODE
from iXBRLViewerPlugin.plugin import IXBRLViewerPluginData

SCRIPT = b"console.log('viewer');\n"


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "ixbrlviewer.js"
    path.write_bytes(SCRIPT)
    return path


def controller(useStubViewer: bool = False) -> tuple[Mock, Mock]:
    builder = Mock(reportCount=1, useStubViewer=useStubViewer)
    pd = IXBRLViewerPluginData("ixbrl-viewer")
    pd.builder = builder
    cntlr = Mock()
    cntlr.getPluginData.return_value = pd
    return cntlr, builder


def test_inline_script_embeds_the_script(script: Path, tmp_path: Path) -> None:
    cntlr, builder = controller()
    out = tmp_path / "out"
    generateViewer(cntlr, str(out), viewerURL=str(script), inlineScript=True)
    expected = "data:text/javascript;base64," + base64.b64encode(SCRIPT).decode("ascii")
    builder.createViewer.assert_called_once()
    assert builder.createViewer.call_args.kwargs["scriptUrl"] == expected
    builder.createViewer.return_value.save.assert_called_once_with(str(out), zipOutput=False, copyScriptPath=None)


def test_inline_script_not_with_no_copy_script(script: Path, tmp_path: Path) -> None:
    cntlr, builder = controller()
    generateViewer(cntlr, str(tmp_path / "out"), viewerURL=str(script), copyScript=False, inlineScript=True)
    builder.createViewer.assert_not_called()
    assert cntlr.addToLog.call_args.kwargs["messageCode"] == ERROR_MESSAGE_CODE


def test_copy_script_is_unchanged(script: Path, tmp_path: Path) -> None:
    cntlr, builder = controller()
    out = tmp_path / "out"
    generateViewer(cntlr, str(out), viewerURL=str(script))
    assert builder.createViewer.call_args.kwargs["scriptUrl"] == "ixbrlviewer.js"
    builder.createViewer.return_value.save.assert_called_once_with(str(out), zipOutput=False, copyScriptPath=script.resolve())


def test_inline_script_needs_the_script(tmp_path: Path) -> None:
    cntlr, builder = controller()
    generateViewer(cntlr, str(tmp_path / "out"), viewerURL=str(tmp_path / "missing.js"), inlineScript=True)
    builder.createViewer.assert_not_called()
    assert cntlr.addToLog.call_args.kwargs["messageCode"] == EXCEPTION_MESSAGE_CODE


def test_inline_script_not_in_stub_viewer(script: Path, tmp_path: Path) -> None:
    cntlr, builder = controller(useStubViewer=True)
    generateViewer(cntlr, str(tmp_path / "out"), viewerURL=str(script), inlineScript=True)
    builder.createViewer.assert_not_called()
    assert cntlr.addToLog.call_args.kwargs["messageCode"] == ERROR_MESSAGE_CODE

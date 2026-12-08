from collector.report import _pretty


def test_method_markers_become_verbs():
    assert _pretty("REPORT_DOWNLOAD <_/epd/epd.pdf") == "REPORT_DOWNLOAD GET /epd/epd.pdf"
    assert _pretty("SUDIR >_/sps/login/methods/password") == (
        "SUDIR POST /sps/login/methods/password"
    )
    assert _pretty("X *_/a") == "X DELETE /a"
    assert _pretty("X ^_/a") == "X PUT /a"
    assert _pretty("X OPTIONS_/a") == "X OPTIONS /a"


def test_names_without_markers_are_untouched():
    assert _pretty(".DP users_nt_prod") == ".DP users_nt_prod"
    assert _pretty("TCS_Получение ЕПД") == "TCS_Получение ЕПД"

from cutaway import debuglog


def test_credentials_never_reach_the_log():
    debuglog.secret('typed-in-pass')  # secret-scan: allow
    # made-up credentials, to show they are hidden
    text = '\n'.join(
        [
            'sftp://ann:hunter22@example.com/site',  # secret-scan: allow
            'https://example.com/a?token=abc123&page=2',  # secret-scan: allow
            'Authorization: Bearer abc.def',  # secret-scan: allow
            'https://discord.com/api/webhooks/123/AbCd_ef-1',  # secret-scan: allow
            'password = typed-in-pass',  # secret-scan: allow
            'ghp_abcdefghijklmnopqrstuvwxyz0123',  # secret-scan: allow
            '-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----',  # secret-scan: allow
            'api_key: "q1w2e3"',  # secret-scan: allow
        ]
    )
    out = debuglog.clean(text)
    for gone in ('hunter22', 'abc123', 'abc.def', 'AbCd_ef-1', 'typed-in-pass', 'ghp_', 'OPENSSH', 'q1w2e3'):  # secret-scan: allow
        assert gone not in out
    assert 'page=2' in out and 'example.com' in out


def test_ordinary_words_stay():
    assert debuglog.clean('the token count and the key frame') == 'the token count and the key frame'


def test_debug_comes_out_of_the_arguments(monkeypatch):
    monkeypatch.delenv('X_DEBUG', raising=False)
    assert debuglog.take(['--debug', 'build'], 'X') == (['build'], '')
    assert debuglog.take(['build', '--debug=/tmp/a.log'], 'X') == (['build'], '/tmp/a.log')
    assert debuglog.take(['build', '--', '--debug'], 'X') == (['build', '--', '--debug'], None)
    monkeypatch.setenv('X_DEBUG', '1')
    assert debuglog.take(['build'], 'X') == (['build'], '')

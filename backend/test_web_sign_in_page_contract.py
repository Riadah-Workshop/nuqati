"""Sign-in page (29 December 2026): the Solutions emblem is a watermark in the background, not a picture in the card."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
CSS = (WEB / "sign-in.css").read_text(encoding="utf-8")
SIGN_IN = APP.split("if(!token || !me) return", 1)[1].split("\n", 1)[0]


def test_the_stock_logo_picture_is_gone_and_an_uploaded_logo_stays():
    assert "src={logo}" not in SIGN_IN
    assert "{branding.logo_data&&<img src={branding.logo_data} alt=\"\"/>}" in SIGN_IN
    assert '.login-card img[src="/solutions-logo.png"]{display:none}' in CSS


def test_the_emblem_is_drawn_behind_every_sign_in_screen():
    assert ".login-screen::before{" in CSS and "mask:url(./solutions-emblem-tone.svg)" in CSS
    assert "pointer-events:none" in CSS
    tone = (WEB / "solutions-emblem-tone.svg").read_text(encoding="utf-8")
    assert tone.count("<path") == 5 and "#243240" not in tone
    assert "import './sign-in.css'; import './appearance.css';" in (WEB / "main.tsx").read_text(encoding="utf-8")


def test_the_form_follows_common_sign_in_practice():
    assert "'Sign in':'تسجيل الدخول'" in SIGN_IN and "'Secure fleet management':'إدارة آمنة للأسطول'" in SIGN_IN
    assert 'disabled={signingIn}' in SIGN_IN and "if(signingIn)return;setSigningIn(true);" in APP
    assert '<label htmlFor="nq-signin-password">' in SIGN_IN and 'id="nq-signin-password"' in SIGN_IN
    assert SIGN_IN.index('className="nq-signin-link"') < SIGN_IN.index('className="nq-password-field"') < SIGN_IN.index('className="primary" disabled')
    assert '<div className="notice" role="alert">{loginError}</div>' in SIGN_IN
    assert SIGN_IN.index("<AppDownload lang={lang}/>") < SIGN_IN.index('<footer className="nq-signin-foot">')

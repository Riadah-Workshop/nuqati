"""The password of a dashboard account (web dashboard and Nuqati Manager), December 2026.

At least 12 characters (as before), and three rules that stop the passwords people try first, as the large account services do:
not the account's own email name, not one or two characters repeated, not digits only, and not a common word with only numbers
or symbols added ("Password2026!", "Nuqati@12345"). Long passphrases of any characters are welcome; nothing forces a symbol or a capital
(NIST SP 800-63B). Used where a dashboard password is set: the change in My account, the reset link and the invitation.
The dashboard says the same before sending (web/src/accountUi.ts)."""
import re

MIN_LENGTH = 12
MAX_LENGTH = 128
MESSAGE_LENGTH = 'The password needs 12 to 128 characters'
MESSAGE_WEAK = 'This password is too easy to guess: avoid your email name, repeated characters and a common word with numbers'

# Lower-case letters of the password once digits and symbols are removed. Kept short on purpose and mirrored in accountUi.ts.
COMMON_WORDS = frozenset({
    'password', 'passw', 'passwd', 'qwerty', 'qwertyuiop', 'asdfgh', 'asdfghjkl', 'zxcvbnm', 'abc', 'abcd', 'abcdef', 'abcdefgh',
    'admin', 'administrator', 'welcome', 'letmein', 'iloveyou', 'nuqati', 'riadah', 'alriadah', 'solutions', 'saudi', 'riyadh',
    'khobar', 'company', 'manager', 'fleet', 'user', 'test', 'changeme',
})


def problem(password, email: str = '') -> str:
    """Why this password cannot be set, or '' when it can."""
    if not isinstance(password, str) or not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return MESSAGE_LENGTH
    lowered = password.lower()
    if len(set(lowered)) <= 2:
        return MESSAGE_WEAK
    letters = re.sub(r'[^a-z]', '', lowered)
    if letters in COMMON_WORDS or lowered.isdigit() or (not letters and len(set(lowered)) < 6):
        return MESSAGE_WEAK
    name = str(email or '').split('@', 1)[0].lower()
    if len(name) >= 4 and name in lowered:
        return MESSAGE_WEAK
    return ''

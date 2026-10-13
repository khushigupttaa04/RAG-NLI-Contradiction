"""
Claim filter shared by rag/ (indexing) and api/ (live /check).

is_claim(text) -> False for posts that state no position:
announcements, thank-yous, greetings/holidays, endorsements, fundraising,
shared headlines/press releases, and numbered thread fragments.
Built from the feasibility study, where these produced most false contradictions.
"""
import re

NON_CLAIM = re.compile(
    r"\b("
    r"tune in|tuning in|watch|live ?stream|going live|join (?:me|us)|tonight at|"
    r"thank you|thanks|grateful|happy birthday|wishing|congrat\w*|"
    r"merry christmas|happy (?:new year|thanksgiving|easter|hanukkah|diwali|"
    r"mother'?s day|father'?s day|veterans day|independence day|4th|fourth)|"
    r"endorse\w*|proud to support|prayers?|praying|condolences|rest in peace|"
    r"chip in|pitch in|donate|episode|podcast"
    r")\b",
    re.I,
)

# Shared links / press releases: "RELEASE: ...", "ICYMI", ".@FoxNews: ..."
HEADLINE = re.compile(r"^\s*(RELEASE:|ICYMI|NEW:|BREAKING|\.?@\w+\s*:)", re.I)

# Thread fragments: "2. ...", "3) ...", "1/ ...", "... (2/5)", "... 4/x"
# (dates such as 9/11 or 24/7 in the middle of a sentence are NOT matched)
THREAD = re.compile(
    r"^\s*\d{1,2}\s*[.)]\s"            # 2. ... / 3) ...
    r"|^\s*\(?\d{1,2}/(?:\d{1,2}|x)?\)?\s"  # 1/ ... / 1/5 ... / (2/5) ...
    r"|\s\(?\d{1,2}/(?:\d{1,2}|x)\)?\s*$",  # ... 2/5 / ... (4/x)
    re.I,
)

MIN_WORDS = 5


def is_claim(text: str) -> bool:
    """True if the post could state a position worth checking."""
    if not isinstance(text, str) or len(text.split()) < MIN_WORDS:
        return False
    return not (NON_CLAIM.search(text) or HEADLINE.search(text) or THREAD.search(text))


if __name__ == "__main__":
    tests = [
        ("We must protect Social Security and Medicare from any cuts.", True),
        ("Never forget the heroes of 9/11 and the families they left behind.", True),
        ("Our nurses work 24/7 and deserve fair pay for that work.", True),
        ("I'll be on @TheReidOut tonight at 7:15 PM ET. Tune in!", False),
        ("Thank you, @JackBlack! I'm grateful to have you on #TeamWarren.", False),
        ("From my family to yours, Merry Christmas to everyone celebrating!", False),
        ("RELEASE: Cruz BLASTS Google for targeting conservative media.", False),
        (".@FoxNews: Cruz slams Rosenstein on Russia probe", False),
        ("2. DeJoy cut back on overtime when our USPS workers need it.", False),
        ("ALL OF THESE FACTS strongly suggest the virus escaped 4/x", False),
        ("Don't miss episode 143 of #Verdict with @michaeljknowles.", False),
    ]
    bad = [(t, e) for t, e in tests if is_claim(t) != e]
    for t, e in bad:
        print("FAIL", e, t)
    print(f"{len(tests) - len(bad)}/{len(tests)} tests passed")

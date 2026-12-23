"""R8C-NEW-25: a quiz correction must quote the expected answer word for word."""
from app import learning


def test_paraphrased_composite_answer_is_rejected():
    answer = "La Terre effectue une révolution en environ 365 jours. La Terre effectue une rotation en environ 24 heures."
    explanation = ("La Terre effectue une révolution en environ 365 jours, ce qui signifie qu'elle fait un tour "
                   "complet autour du Soleil. La Terre effectue une rotation en environ 24 heures.")
    assert not learning._quoted_answer(answer, explanation)
    assert learning._grounded_answer(answer, explanation)       # the old, looser test accepted it


def test_exact_quote_is_accepted_whatever_case_and_punctuation():
    assert learning._quoted_answer("Neptune", "Selon [Page 3], NEPTUNE est la planète la plus éloignée.")
    assert learning._quoted_answer("24 heures", "La rotation dure environ 24 heures.")
    assert not learning._quoted_answer("", "Texte quelconque.")

from app import course_sites


def test_sites_are_link_only_lists():
    for site in ("alison", "cursa"):
        result = course_sites.query_site_courses(site, limit=500)
        assert result["total"] > 20
        for item in result["items"]:
            assert item["url"].startswith("https://")
            assert set(item) <= {"site", "title", "url", "duration", "topics", "language"}


def test_french_topic_matches_english_alison_titles():
    titles = [i["title"] for i in course_sites.query_site_courses("alison", "réseaux")["items"]]
    assert titles and any("Network" in t for t in titles)
    assert course_sites.query_site_courses("cursa", "SQL")["total"] >= 1


def test_search_links():
    assert course_sites.search_link("alison", "SQL server") == "https://alison.com/courses?query=SQL+server"
    assert course_sites.search_link("cursa", "SQL") == ""
    assert course_sites.matches("Base de données SQL", "donnees sql")


def test_exam_codes_without_dash():
    from app import learn_import
    assert learn_import.token_in("az900", "az-900t00 : presentation")
    assert learn_import.token_in("md-102", "cours md102")
    assert not learn_import.token_in("az900", "az-104")

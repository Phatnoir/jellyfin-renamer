"""
Tests for title cleaning and full filename transformation.

These tests verify the complete pipeline: messy filename -> clean output.
"""

import json

import pytest
from renamer.cleaner import clean_title
from renamer.parser import get_season_episode, EpisodeInfo
from renamer.operations import get_episode_title, build_filename
from pathlib import Path


class TestTitleCleaning:
    """Test title extraction from messy filenames."""

    @pytest.mark.parametrize("input_filename,expected_title", [
        # Quality boundary detection
        ("Pilot.720p.WEB-DL.x264-GROUP", "Pilot"),
        ("Title.Here.1080p.BluRay", "Title Here"),
        ("Multi.Word.Title.2160p.HEVC", "Multi Word Title"),

        # Technical metadata removal
        ("Title.WEB-DL.x264-KILLERS", "Title"),
        ("Title.HDTV.XviD-LOL", "Title"),
        ("Title.AMZN.WEB-DL.DDP5.1", "Title"),

        # Regression: platform tag as the ENTIRE remaining title (nothing
        # before it to strip against) must still resolve to empty, not "NF"
        ("NF.WEB-DL.1080p-AsiaOne-Kyle", ""),

        # XviD/DivX as first technical indicator (no quality prefix)
        # Regression test: XviD must work as boundary even without 720p/HDTV before it
        ("Title.XviD-AFG[eztv]", "Title"),
        ("Title.DivX-GROUP", "Title"),

        # Release group removal
        ("Title-DIMENSION", "Title"),
        ("Title-LOL", "Title"),
        ("Title-YTS", "Title"),

        # Preserve meaningful content
        ("What...", "What..."),
        ("Title.(Part.1).720p", "Title (Part 1)"),
    ])
    def test_clean_title(self, input_filename: str, expected_title: str):
        """Test that clean_title extracts the right title."""
        result = clean_title(input_filename)
        print(f'"{input_filename}" -> "{result}" (expected: "{expected_title}")')
        assert result == expected_title


class TestFullTransformation:
    """Test the complete filename transformation pipeline."""

    @pytest.mark.parametrize("input_filename,series_name,expected_output", [
        # Standard TV shows
        (
            "Breaking.Bad.S01E01.Pilot.720p.WEB-DL.x264-GROUP.mkv",
            "Breaking Bad (2008)",
            "Breaking Bad (2008) - S01E01 - Pilot.mkv"
        ),
        (
            "Doctor.Who.2005.S05E04.Time.Of.The.Angels.HDTV.XviD-FoV.avi",
            "Doctor Who (2005)",
            "Doctor Who (2005) - S05E04 - Time Of The Angels.avi"
        ),
        (
            "The.Office.S02E15.1080p.BluRay.mkv",
            "The Office (2005)",
            "The Office (2005) - S02E15.mkv"  # No title extracted
        ),
        # XviD as first technical indicator (no quality like 720p before it)
        # Regression test for: XviD must be recognized as boundary without preceding quality
        (
            "Mr.Inbetween.S01E04.XviD-AFG[eztv].avi",
            "Mr Inbetween (2018)",
            "Mr Inbetween (2018) - S01E04.avi"  # No spurious "XviD-AFG" title
        ),

        # Already-renamed files with parenthesized year and quality in parens
        (
            "Pluribus (2025) - S01E01 - We Is Us (1080p ATVP WEB-DL x265 Ghost).mkv",
            "Pluribus (2025)",
            "Pluribus (2025) - S01E01 - We Is Us.mkv"
        ),

        # Anime (with anime mode)
        (
            "[Erai-raws] Cyberpunk - Edgerunners - 01 [1080p][Multiple Subtitle].mkv",
            "Cyberpunk Edgerunners (2022)",
            "Cyberpunk Edgerunners (2022) - S01E01.mkv"
        ),

        # Regression: platform tag (NF) left as the entire remaining title
        # after series name + quality stripping must not leak through
        (
            "Last.Samurai.Standing.S01E01.NF.WEB-DL.1080p-AsiaOne-Kyle.mkv",
            "Last Samurai Standing (2025)",
            "Last Samurai Standing (2025) - S01E01.mkv"  # No title extracted
        ),
    ])
    def test_full_transformation(
        self,
        input_filename: str,
        series_name: str,
        expected_output: str
    ):
        """Test the complete input -> output transformation."""
        # Determine if anime mode
        anime_mode = input_filename.startswith("[")

        # Parse episode
        episode_info = get_season_episode(input_filename, anime_mode=anime_mode)
        assert episode_info is not None, f"Failed to parse: {input_filename}"

        # Get title
        title = get_episode_title(
            input_filename,
            episode_info,
            series_name,
            seen_titles=set(),
        )

        # Build filename
        extension = Path(input_filename).suffix.lstrip('.')
        result = build_filename(
            episode_info,
            title if title else None,
            extension,
            series_name,
            "Show (Year) - SxxExx - Title",
            Path("/fake/path"),  # Not used for this format
        )

        print(f"{input_filename}")
        print(f"  -> {result}")
        print(f"  expected: {expected_output}")

        assert result == expected_output


_NUMBER_DASH_CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "filenames.json").read_text(encoding="utf-8")
)["episode_patterns"]["number_dash_title"]


class TestNumberDashTitleExtraction:
    """Titles from "Show 1 - Title.mkv" names: the show + number prefix is dropped."""

    @pytest.mark.parametrize("case", _NUMBER_DASH_CASES, ids=[c["input"] for c in _NUMBER_DASH_CASES])
    def test_title(self, case: dict):
        info = get_season_episode(case["input"])
        assert info is not None
        assert get_episode_title(case["input"], info, case["series"], set()) == case["expected_title"]


class TestDefaultFormat:
    """Test with the default 'Show - SxxExx - Title' format (no year in output)."""

    def test_pluribus_default_format(self):
        """Real-world test: Pluribus files with default format."""
        from renamer.operations import OutputFormat

        input_filename = "Pluribus (2025) - S01E01 - We Is Us (1080p ATVP WEB-DL x265 Ghost).mkv"
        series_name = "Pluribus (2025)"
        expected_output = "Pluribus - S01E01 - We Is Us.mkv"

        episode_info = get_season_episode(input_filename)
        assert episode_info is not None

        title = get_episode_title(input_filename, episode_info, series_name, set())

        extension = Path(input_filename).suffix.lstrip('.')
        result = build_filename(
            episode_info,
            title if title else None,
            extension,
            series_name,
            OutputFormat.SHOW_SXXEXX_TITLE,  # Default format
            Path("/fake/Pluribus (2025)"),
        )

        print(f"{input_filename}")
        print(f"  -> {result}")
        print(f"  expected: {expected_output}")

        assert result == expected_output


class TestEdgeCases:
    """Test edge cases and tricky filenames."""

    def test_web_in_title_preserved(self):
        """The word 'Web' in titles should not be stripped."""
        # "Charlotte's Web" should keep "Web"
        result = clean_title("Charlottes.Web.720p")
        print(f'"Charlottes.Web.720p" -> "{result}"')
        assert "Web" in result or "web" in result.lower()

    def test_ellipsis_preserved(self):
        """Ellipsis in titles should be preserved."""
        result = clean_title("What....720p")
        print(f'"What....720p" -> "{result}"')
        assert "..." in result

    def test_part_numbers_preserved(self):
        """Part numbers like (Part 1) should be preserved."""
        result = clean_title("Episode.Title.(Part.1).720p")
        print(f'"Episode.Title.(Part.1).720p" -> "{result}"')
        assert "Part 1" in result or "Part.1" in result


class TestDotSemantics:
    """
    Regression: dots are word separators, except inside dotted acronyms and
    decimals. Treating every dot as a separator turned an already-correct
    "Timecop - S01E08 - D.O.A..mkv" into "D O A".
    """

    @pytest.mark.parametrize("input_filename,series_name,expected_title", [
        # Acronyms keep their dots in human-formatted names
        ("Timecop - S01E08 - D.O.A..mkv", "Timecop (1997)", "D.O.A."),
        ("Timecop - S01E09 - The Future, Jack, the Future.mkv", "Timecop (1997)", "The Future, Jack, the Future"),

        # Scene-style: dots are separators
        ("Breaking.Bad.S01E01.Pilot.720p.WEB-DL.x264-GROUP.mkv", "Breaking Bad (2008)", "Pilot"),
        ("Doctor.Who.2005.S05E04.Time.Of.The.Angels.HDTV.XviD-FoV.avi", "Doctor Who (2005)", "Time Of The Angels"),

        # Scene-style, but acronyms and decimals keep their dots
        # (the boundary cut at ".720p" consumes the acronym's final dot)
        ("Timecop.1997.S01E08.D.O.A.720p.WEB.x264-GRP.mkv", "Timecop (1997)", "D.O.A"),
        ("Show.S01E01.Version.2.0.1080p.mkv", "Show", "Version 2.0"),

        # Mixed spaces and dot separators: dots between words are still separators
        ("Show - S01E01 - Episode.Title.mkv", "Show", "Episode Title"),
        ("Show.Name S01E01 Episode.Title.720p.mkv", "Show Name", "Episode Title"),

        # A dot followed by a space is punctuation, not a separator
        ("Show - S01E03 - Mr. Smith Goes to Washington.mkv", "Show", "Mr. Smith Goes to Washington"),
        ("Show - S01E04 - St. Louis Blues, Pt. 2.mkv", "Show", "St. Louis Blues, Pt. 2"),
        ("Show.S01E06.Mr.Robot.720p.mkv", "Show", "Mr Robot"),

        # Leftover dot from tag removal is dropped; a real ellipsis is not
        ("Show - S01E01 - Pilot.PROPER.mkv", "Show", "Pilot"),
        ("Show - S01E01 - Pilot. PROPER.mkv", "Show", "Pilot"),
        ("Show - S01E01 - Title. [Group].mkv", "Show", "Title"),
        ("Show - S01E02 - Wait for It....mkv", "Show", "Wait for It..."),
    ])
    def test_episode_title(self, input_filename: str, series_name: str, expected_title: str):
        episode_info = get_season_episode(input_filename)
        assert episode_info is not None

        result = get_episode_title(input_filename, episode_info, series_name)
        print(f'"{input_filename}" -> "{result}" (expected: "{expected_title}")')
        assert result == expected_title


class TestShortenedSeriesNameIsNotATitle:
    """
    Guards the "title contained in the series name" check in
    validate_episode_title. When a filename uses a shortened show name
    ("Office" for "The Office"), series stripping misses it and the leftover
    looks like a title. The check rejects it; without it these files would be
    named "The Office - S02E03 - Office.mkv". Removing the check broke none of
    the other tests, so these cases are the only thing pinning it.
    """

    @pytest.mark.parametrize("input_filename,series_name,expected_title", [
        # Shortened series name with no episode title: no title, not a fragment
        ("Office.S02E03.mkv", "The Office (2005)", ""),
        ("Agents.of.SHIELD.S01E01.mkv", "Marvel's Agents of S.H.I.E.L.D. (2013)", ""),

        # Control: a real title after the full series name still survives
        ("Doctor.Who.S01E01.Rose.mkv", "Doctor Who (2005)", "Rose"),
    ])
    def test_episode_title(self, input_filename: str, series_name: str, expected_title: str):
        episode_info = get_season_episode(input_filename)
        assert episode_info is not None

        result = get_episode_title(input_filename, episode_info, series_name)
        print(f'"{input_filename}" -> "{result}" (expected: "{expected_title}")')
        assert result == expected_title

    @pytest.mark.parametrize("input_title,expected_title", [
        ("Agents.of.S.H.I.E.L.D.", "Agents of S.H.I.E.L.D."),
        ("S.H.I.E.L.D.Rises", "S.H.I.E.L.D Rises"),
        ("I.Am.A.Dalek", "I Am A Dalek"),
    ])
    def test_clean_title(self, input_title: str, expected_title: str):
        result = clean_title(input_title)
        print(f'"{input_title}" -> "{result}" (expected: "{expected_title}")')
        assert result == expected_title

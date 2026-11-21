"""Unit tests for academic reference parsing and text extraction in Core domain."""

from core.domain.entities.reference import (
    extract_references_from_text,
    parse_reference_item,
)


def test_parse_reference_item_preserves_title_when_author_has_middle_initial() -> None:
    """Author middle initials like 'Quoc V. Le.' must NOT truncate the title to 'Le'."""
    cases = [
        (
            "[3] Denny Britz, Anna Goldie, Minh-Thang Luong, and Quoc V. Le. "
            "Massive exploration of neural machine translation architectures. "
            "arXiv preprint arXiv:1703.03906, 2017.",
            "Massive exploration of neural machine translation architectures",
            2017,
            "1703.03906",
        ),
        (
            "[8] Chris Dyer, Adhiguna Kuncoro, Miguel Ballesteros, and Noah A. Smith. "
            "Recurrent neural network grammars. In NAACL, 2016.",
            "Recurrent neural network grammars",
            2016,
            None,
        ),
        (
            "[9] Jonas Gehring, Michael Auli, David Grangier, Denis Yarats, and Yann N. Dauphin. "
            "Convolutional sequence to sequence learning. arXiv:1705.03122v2, 2017.",
            "Convolutional sequence to sequence learning",
            2017,
            "1705.03122v2",
        ),
    ]
    for idx, (raw, expected_title, expected_year, expected_arxiv) in enumerate(cases, start=1):
        parsed = parse_reference_item(raw, idx)
        assert parsed.parsed.title == expected_title
        assert parsed.parsed.year == expected_year
        assert parsed.parsed.arxiv_id == expected_arxiv
        assert len(parsed.parsed.authors) >= 3


def test_parse_reference_item_apa_with_lettered_year_and_ligatures() -> None:
    """APA citations with (2014a) and PDF ligatures parse clean authors, title, and year."""
    raw = (
        "Cho, K., van Merrienboer, B., Gulcehre, C., Bougares, F., Schwenk, H., and Bengio, Y. "
        "(2014a). Learning phrase representations using RNN encoder-decoder for statistical "
        "machine translation. In Proceedings of EMNLP 2014."
    )
    parsed = parse_reference_item(raw, 1)
    assert parsed.parsed.title == (
        "Learning phrase representations using RNN encoder-decoder for statistical "
        "machine translation"
    )
    assert parsed.parsed.year == 2014
    assert any("Cho" in a for a in parsed.parsed.authors)
    assert any("Bengio" in a for a in parsed.parsed.authors)


def test_extract_references_from_text_splits_unnumbered_author_year_entries() -> None:
    """Author-year bibliography without [1]/1. markers must split into separate references."""
    text = (
        "Axelrod, A., He, X., and Gao, J. (2011). Domain adaptation via pseudo in-domain\n"
        "data selection. In Proceedings of EMNLP, pages 355-362.\n"
        "Bastien, F., Lamblin, P., Pascanu, R., Bergstra, J., and Bengio, Y. (2012). Theano:\n"
        "new features and speed improvements. NIPS Workshop.\n"
        "Cho, K., van Merrienboer, B., Bahdanau, D., and Bengio, Y. (2014b). On the properties\n"
        "of neural machine translation: Encoder-Decoder approaches. In SSST.\n"
        "Graves, A. (2013). Generating sequences with recurrent neural networks.\n"
        "arXiv:1308.0850 [cs.NE].\n"
        "Zeiler, M. D. (2012). ADADELTA: An adaptive learning rate method.\n"
        "arXiv:1212.5701 [cs.LG]."
    )
    extracted = extract_references_from_text(text)
    assert len(extracted) == 5
    assert extracted[0].parsed.year == 2011
    assert "Domain adaptation" in (extracted[0].parsed.title or "")
    assert extracted[1].parsed.year == 2012
    assert "Theano" in (extracted[1].parsed.title or "")
    assert extracted[2].parsed.year == 2014
    assert extracted[3].parsed.arxiv_id == "1308.0850"
    assert extracted[4].parsed.arxiv_id == "1212.5701"


def test_parse_reference_preserves_titles_with_colons_questions_and_linewrap_hyphens() -> None:
    resnet = (
        "[11] Kaiming He, Xiangyu Zhang, Shaoqing Ren, and Jian Sun. "
        "Deep residual learning for im-\n age recognition. In Proceedings of the IEEE "
        "Conference on Computer Vision and Pattern Recognition (CVPR), 2016."
    )
    lstm_grad = (
        "[12] Sepp Hochreiter, Yoshua Bengio, Paolo Frasconi, and Jürgen Schmidhuber. "
        "Gradient flow in recurrent nets: the difficulty of learning long-term dependencies, 2001."
    )
    active_mem = (
        "[16] Łukasz Kaiser and Samy Bengio. Can active memory replace attention? "
        "In Advances in Neural Information Processing Systems, (NIPS), 2016."
    )
    adam = (
        "[20] Diederik Kingma and Jimmy Ba. Adam: A method for stochastic optimization. "
        "arXiv preprint arXiv:1412.6980, 2014."
    )
    compound = (
        "[21] Jane Doe. Pre- and post-training end-to-end models for machine "
        "translation. arXiv:2301.00001, 2023."
    )

    p11 = parse_reference_item(resnet, 11).parsed
    p12 = parse_reference_item(lstm_grad, 12).parsed
    p16 = parse_reference_item(active_mem, 16).parsed
    p20 = parse_reference_item(adam, 20).parsed
    p21 = parse_reference_item(compound, 21).parsed

    assert p11.title == "Deep residual learning for image recognition"
    assert p12.authors[-1] == "Jürgen Schmidhuber"
    assert (
        p12.title
        == "Gradient flow in recurrent nets: the difficulty of learning long-term dependencies"
    )
    assert p12.year == 2001
    assert p16.title == "Can active memory replace attention?"
    assert p20.authors == ["Diederik Kingma", "Jimmy Ba"]
    assert p20.title == "Adam: A method for stochastic optimization"
    assert p20.arxiv_id == "1412.6980"
    assert p21.title == "Pre- and post-training end-to-end models for machine translation"


def test_lncs_colon_author_style_still_parses_cleanly() -> None:
    lncs = (
        "[1] Abdin, M., Aneja, J., Zhou, X.: Phi-3 technical report: a highly capable model (2024)"
    )
    parsed = parse_reference_item(lncs, 1).parsed
    assert "Phi-3 technical report" in (parsed.title or "")
    assert "Zhou, X." in parsed.authors


def test_resolved_academic_reference_sync_access_status() -> None:
    from core.domain.entities.reference import ResolvedAcademicReference

    ref_open_access = ResolvedAcademicReference(
        ref_index=1,
        raw_text="...",
        title="Sample Title",
        open_access_pdf_url="https://arxiv.org/pdf/1234.5678.pdf",
    )
    assert ref_open_access.access_status == "open_access_pdf"

    ref_paywalled_doi = ResolvedAcademicReference(
        ref_index=2,
        raw_text="...",
        title="Sample Title",
        doi="10.1145/1234567",
    )
    assert ref_paywalled_doi.access_status == "paywalled"

    ref_paywalled_landing = ResolvedAcademicReference(
        ref_index=3,
        raw_text="...",
        title="Sample Title",
        landing_url="https://ieeexplore.ieee.org/document/123456",
    )
    assert ref_paywalled_landing.access_status == "paywalled"

    ref_no_public = ResolvedAcademicReference(
        ref_index=4,
        raw_text="...",
        title="Sample Title",
    )
    assert ref_no_public.access_status == "no_public_pdf"

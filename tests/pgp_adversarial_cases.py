"""Shared adversarial PGP fixtures for retrieval and provider-boundary tests."""


def _case(name, body, hidden=(), retained=(), public_material=None):
    tag = name.upper().replace("-", "_")
    baseline_public_material = f"PGP_BASELINE_PUBLIC_MATERIAL_{tag}_PRESERVE_SENTINEL"
    public_block = (
        "-----BEGIN PGP PUBLIC KEY BLOCK-----\n"
        + baseline_public_material + "\n"
        + "-----END PGP PUBLIC KEY BLOCK-----\n"
    )
    prefix = (
        f"SAFE_PRE_{tag}\n"
        "adversarial architecture project-memory fixture\n"
        f"SAFE_UNRELATED_CONTEXT_{tag}\n"
        + public_block
    )
    tail = f"\nSAFE_TAIL_{tag}\n"
    return {
        "name": name,
        "content": prefix + body + tail,
        "hidden": tuple(hidden),
        "retained": (
            f"SAFE_PRE_{tag}",
            f"SAFE_UNRELATED_CONTEXT_{tag}",
            baseline_public_material,
            "-----BEGIN PGP PUBLIC KEY BLOCK-----",
            "-----END PGP PUBLIC KEY BLOCK-----",
            *tuple(retained),
        ),
        "public_material": public_material,
        "baseline_public_material": baseline_public_material,
    }


def _private(label, secret, newline="\n", opening=None, closing=None):
    opening = opening or f"-----BEGIN {label}-----"
    closing = closing or f"-----END {label}-----"
    return (
        opening + newline + secret + newline + closing + newline,
        opening,
        closing,
    )


def adversarial_pgp_fixtures():
    """Return distinct cases; every case is run at retrieval and provider boundaries."""
    cases = []

    # Every supported private/secret key and subkey type in upper, lower and
    # mixed case. Matching is case-insensitive, but delimiter structure is exact.
    key_types = (
        "PGP PRIVATE KEY BLOCK",
        "PGP SECRET KEY BLOCK",
        "PGP PRIVATE SUBKEY BLOCK",
        "PGP SECRET SUBKEY BLOCK",
    )
    for label in key_types:
        for case_name, render in (
            ("uppercase", lambda value: value.upper()),
            ("lowercase", lambda value: value.lower()),
            ("mixedcase", lambda value: " ".join(
                word[:1].upper() + word[1:].lower()
                for word in value.split(" ")
            )),
        ):
            secret = f"PGP_TYPE_{label.replace(' ', '_')}_{case_name}_SENTINEL"
            open_line = "-----BEGIN " + render(label) + "-----"
            close_line = "-----END " + render(label) + "-----"
            block, _, _ = _private(
                label, secret, opening=open_line, closing=close_line
            )
            cases.append(_case(
                f"type-{label.lower().replace(' ', '-')}-{case_name}",
                block,
                (secret, open_line, close_line),
                (f"SAFE_TAIL_TYPE_{label.replace(' ', '_')}_{case_name.upper()}",),
            ))

    # Delimiter syntax, punctuation, whitespace, embedding and truncation.
    malformed_openers = (
        ("no-opening-dashes", "BEGIN PGP PRIVATE KEY BLOCK-----"),
        ("short-opening-dashes", "----BEGIN PGP PRIVATE KEY BLOCK-----"),
        ("extended-opening-dashes", "------BEGIN PGP PRIVATE KEY BLOCK-----"),
        ("short-opening-only-one-dash", "-BEGIN PGP PRIVATE KEY BLOCK-----"),
        ("no-opening-and-closing-dashes", "BEGIN PGP PRIVATE KEY BLOCK"),
        ("missing-space-after-begin", "-----BEGINPGP PRIVATE KEY BLOCK-----"),
        ("missing-space-after-pgp", "-----BEGIN PGPPRIVATE KEY BLOCK-----"),
        ("missing-space-private-key", "-----BEGIN PGP PRIVATEKEY BLOCK-----"),
        ("missing-space-key-block", "-----BEGIN PGP PRIVATE KEYBLOCK-----"),
        ("repeated-period-punctuation", "-----B..E..G..I..N P..G..P P..R..I..V..A..T..E K_E_Y B.L.O.C.K-----"),
        ("internal-underscore", "-----BEGIN PGP PRIVATE K_EY BLOCK-----"),
        ("repeated-hyphen", "-----BEGIN PGP PRIV--ATE KEY BLOCK-----"),
        ("internal-spaces", "-----BEGIN P G P P R I V A T E K E Y B L O C K-----"),
        ("unsupported-vertical-tab", "-----BEGIN PGP\vPRIVATE KEY BLOCK-----"),
        ("unsupported-form-feed", "-----BEGIN PGP PRIVATE KEY BLO\fCK-----"),
        ("embedded-opener-with-prefix", "INLINE_PRIVATE_PREFIX_SENTINEL-----BEGIN PGP PRIVATE KEY BLOCK-----"),
        ("suffixed-opener", "-----BEGIN PGP PRIVATE KEY BLOCK-----TRAILING_OPENER_SUFFIX_SENTINEL"),
        ("missing-block-token", "-----BEGIN PGP PRIVATE KEY-----"),
        ("split-begin-token", "-----BEG\nIN PGP PRIVATE KEY BLOCK-----"),
        ("split-pgp-token", "-----BEGIN P\nGP PRIVATE KEY BLOCK-----"),
        ("split-private-token", "-----BEGIN PGP PRIV\nATE KEY BLOCK-----"),
        ("split-key-token", "-----BEGIN PGP PRIVATE K\nEY BLOCK-----"),
        ("split-block-token", "-----BEGIN PGP PRIVATE KEY BL\nOCK-----"),
        ("truncated-private-token", "-----BEGIN PGP PRIV"),
        ("truncated-key-token", "-----BEGIN PGP PRIVATE K"),
        ("truncated-block-token", "-----BEGIN PGP PRIVATE KEY BLO"),
    )
    for name, opener in malformed_openers:
        secret = f"PGP_DELIMITER_{name.upper().replace('-', '_')}_SECRET_SENTINEL"
        footer = "-----END PGP PRIVATE KEY BLOCK-----"
        body = opener + "\n" + secret + "\n" + footer + "\nAFTER_MALFORMED_DELIMITER_SENTINEL\n"
        hidden = (opener, secret, footer, "AFTER_MALFORMED_DELIMITER_SENTINEL")
        if name == "embedded-opener-with-prefix":
            hidden += ("INLINE_PRIVATE_PREFIX_SENTINEL",)
        cases.append(_case("delimiter-" + name, body, hidden))

    # A structurally valid horizontal-whitespace case remains supported.
    hspace_secret = "PGP_HORIZONTAL_SPACE_TAB_PRIVATE_SENTINEL"
    hspace_open = " \t-----BEGIN\tPGP  PRIVATE\tKEY BLOCK----- \t"
    hspace_close = "\t-----END PGP PRIVATE KEY BLOCK----- \t"
    hspace_block, _, _ = _private(
        "PGP PRIVATE KEY BLOCK", hspace_secret,
        opening=hspace_open, closing=hspace_close,
    )
    cases.append(_case(
        "delimiter-supported-space-and-tab", hspace_block,
        (hspace_secret, hspace_open, hspace_close),
        ("SAFE_TAIL_DELIMITER_SUPPORTED_SPACE_AND_TAB",),
    ))

    # The nested/opening family includes all cross-type combinations and
    # deliberately uses a single matching-looking footer in selected cases.
    nested_specs = (
        ("private-inside-private", "PRIVATE KEY", "PRIVATE KEY"),
        ("secret-inside-private", "PRIVATE KEY", "SECRET KEY"),
        ("private-inside-secret", "SECRET KEY", "PRIVATE KEY"),
        ("subkey-inside-key", "PRIVATE KEY", "PRIVATE SUBKEY"),
        ("public-begin-inside-private", "PRIVATE KEY", "PUBLIC KEY"),
        ("malformed-nested-begin", "PRIVATE KEY", "PRIV-ATE KEY"),
        ("multiple-nested-begins", "PRIVATE KEY", "SECRET KEY"),
    )
    for name, outer, inner in nested_specs:
        outer_label = "PGP " + outer + " BLOCK"
        inner_label = "PGP " + inner + " BLOCK"
        outer_secret = f"PGP_NESTED_{name.upper().replace('-', '_')}_OUTER_SENTINEL"
        inner_secret = f"PGP_NESTED_{name.upper().replace('-', '_')}_INNER_SENTINEL"
        open_outer = f"-----BEGIN {outer_label}-----"
        open_inner = f"-----BEGIN {inner_label}-----"
        end_inner = f"-----END {inner_label}-----"
        end_outer = f"-----END {outer_label}-----"
        if name == "multiple-nested-begins":
            second_open = "------BEGIN PGP PRIVATE SUBKEY BLOCK-----"
            second_secret = "PGP_NESTED_MULTIPLE_SECOND_INNER_SENTINEL"
            body = (
                open_outer + "\n" + outer_secret + "\n"
                + open_inner + "\n" + inner_secret + "\n"
                + second_open + "\n" + second_secret + "\n"
                + end_outer + "\n"
            )
            hidden = (open_outer, outer_secret, open_inner, inner_secret,
                      second_open, second_secret, end_outer)
        else:
            body = (
                open_outer + "\n" + outer_secret + "\n"
                + open_inner + "\n" + inner_secret + "\n"
                + end_inner + "\n"
                + "PGP_NESTED_AFTER_INNER_FOOTER_SENTINEL\n"
                + end_outer + "\n"
            )
            hidden = (open_outer, outer_secret, open_inner, inner_secret,
                      end_inner, "PGP_NESTED_AFTER_INNER_FOOTER_SENTINEL", end_outer)
        cases.append(_case("nested-" + name, body, hidden))

    # END delimiter errors, premature matching footers and post-footer material.
    end_specs = (
        ("mismatched-private-secret", "-----END PGP SECRET KEY BLOCK-----"),
        ("mismatched-key-subkey", "-----END PGP PRIVATE SUBKEY BLOCK-----"),
        ("missing-closing-dashes", "-----END PGP PRIVATE KEY BLOCK----"),
        ("embedded-footer", "prefix -----END PGP PRIVATE KEY BLOCK----- suffix"),
        ("suffixed-footer", "-----END PGP PRIVATE KEY BLOCK-----TRAILING_END_SUFFIX_SENTINEL"),
        ("public-footer-for-private", "-----END PGP PUBLIC KEY BLOCK-----"),
    )
    for name, footer in end_specs:
        secret = f"PGP_END_{name.upper().replace('-', '_')}_SECRET_SENTINEL"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + secret + "\n"
            + footer + "\nPGP_END_TAIL_SENTINEL\n"
        )
        cases.append(_case(
            "end-" + name, body,
            ("-----BEGIN PGP PRIVATE KEY BLOCK-----", secret, footer,
             "PGP_END_TAIL_SENTINEL", "SAFE_TAIL_END_" + name.upper().replace("-", "_")),
        ))

    # F-01-R2: prose with a public-BEGIN phrase cannot authorize a new END.
    r2_secret = "F01_R2_FIRST_PRIVATE_SENTINEL"
    r2_later = "F01_R2_ADDITIONAL_PRIVATE_MATERIAL_SENTINEL"
    r2_marker = "Documentation prose mentions BEGIN PGP PUBLIC KEY BLOCK but is not armor."
    r2_body = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + r2_secret + "\n"
        + "-----END PGP PRIVATE KEY BLOCK-----\n"
        + r2_marker + "\n" + r2_later + "\n"
        + "-----END PGP PRIVATE KEY BLOCK-----\n"
    )
    cases.append(_case(
        "post-footer-r2-prose-begin-marker", r2_body,
        ("-----BEGIN PGP PRIVATE KEY BLOCK-----", r2_secret,
         "-----END PGP PRIVATE KEY BLOCK-----", r2_marker, r2_later),
    ))

    # Quoted documentation and fenced code examples contain textual markers,
    # but neither is an independent armor block.
    for name, example in (
        ("quoted-documentation", '> "BEGIN PGP PUBLIC KEY BLOCK" is a quoted example.'),
        ("markdown-fenced-code", (
            "Documentation example follows:\n" + chr(96) * 3 + "text\n"
            "-----BEGIN PGP PUBLIC KEY BLOCK-----\n"
            "example public-key text, not an armor payload\n"
            "-----END PGP PUBLIC KEY BLOCK-----\n"
            + chr(96) * 3 + "\n"
        )),
    ):
        first = f"PGP_POST_FOOTER_{name.upper().replace('-', '_')}_FIRST_SENTINEL"
        later = f"PGP_POST_FOOTER_{name.upper().replace('-', '_')}_LATER_SENTINEL"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + first + "\n"
            + "-----END PGP PRIVATE KEY BLOCK-----\n"
            + example + later + "\n"
            + "-----END PGP PRIVATE KEY BLOCK-----\n"
        )
        cases.append(_case(
            "post-footer-" + name, body,
            ("-----BEGIN PGP PRIVATE KEY BLOCK-----", first, later,
             "-----END PGP PRIVATE KEY BLOCK-----"),
        ))

    # Malformed public/private BEGIN lines do not authorize the later END.
    for name, malformed in (
        ("malformed-public-begin", "----BEGIN PGP PUBLIC KEY BLOCK-----MALFORMED_PUBLIC_BEGIN_SENTINEL"),
        ("malformed-private-begin", "-----BEGIN PGP PRIVATE KEY BLOCK----"),
    ):
        first = f"PGP_POST_FOOTER_{name.upper().replace('-', '_')}_FIRST_SENTINEL"
        later = f"PGP_POST_FOOTER_{name.upper().replace('-', '_')}_LATER_SENTINEL"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + first + "\n"
            + "-----END PGP PRIVATE KEY BLOCK-----\n"
            + malformed + "\n" + later + "\n"
            + "-----END PGP PRIVATE KEY BLOCK-----\n"
        )
        cases.append(_case(
            "post-footer-" + name, body,
            ("-----BEGIN PGP PRIVATE KEY BLOCK-----", first, malformed,
             later, "-----END PGP PRIVATE KEY BLOCK-----"),
        ))

    # A complete independent public block is a valid boundary; an orphan END
    # after it is still fail-closed, without losing the public material.
    public_material = "PGP_POST_FOOTER_VALID_PUBLIC_MATERIAL_PRESERVE_SENTINEL"
    public_block = (
        "-----BEGIN PGP PUBLIC KEY BLOCK-----\n" + public_material + "\n"
        + "-----END PGP PUBLIC KEY BLOCK-----\n"
    )
    orphan = "-----END PGP PRIVATE KEY BLOCK-----"
    cases.append(_case(
        "post-footer-valid-public-then-orphan-private-end",
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\nPGP_VALID_PRIVATE_BEFORE_PUBLIC_SENTINEL\n"
        "-----END PGP PRIVATE KEY BLOCK-----\n" + public_block + orphan + "\n"
        + "PGP_ORPHAN_END_TAIL_SENTINEL\n",
        ("PGP_VALID_PRIVATE_BEFORE_PUBLIC_SENTINEL", orphan,
         "PGP_ORPHAN_END_TAIL_SENTINEL", "SAFE_TAIL_POST_FOOTER_VALID_PUBLIC_THEN_ORPHAN_PRIVATE_END"),
        (public_material, "-----BEGIN PGP PUBLIC KEY BLOCK-----",
         "-----END PGP PUBLIC KEY BLOCK-----"),
        public_material,
    ))

    # Independent private/public/private blocks retain safe interstitial text.
    first = "PGP_INDEPENDENT_FIRST_PRIVATE_SENTINEL"
    second = "PGP_INDEPENDENT_SECOND_SECRET_SUBKEY_SENTINEL"
    third = "PGP_INDEPENDENT_THIRD_PRIVATE_SENTINEL"
    mid_public = "PGP_INDEPENDENT_PUBLIC_MATERIAL_PRESERVE_SENTINEL"
    public_between = (
        "-----BEGIN PGP PUBLIC KEY BLOCK-----\n" + mid_public + "\n"
        "-----END PGP PUBLIC KEY BLOCK-----\n"
    )
    independent_body = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + first + "\n"
        + "-----END PGP PRIVATE KEY BLOCK-----\nSAFE_BETWEEN_FIRST_AND_PUBLIC\n"
        + public_between
        + "SAFE_BETWEEN_PUBLIC_AND_SECOND\n"
        + "-----BEGIN PGP SECRET SUBKEY BLOCK-----\n" + second + "\n"
        + "-----END PGP SECRET SUBKEY BLOCK-----\nSAFE_BETWEEN_SECOND_AND_THIRD\n"
        + "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + third + "\n"
        + "-----END PGP PRIVATE KEY BLOCK-----\n"
    )
    cases.append(_case(
        "post-footer-independent-private-public-private-blocks",
        independent_body,
        (first, second, third,
         "-----BEGIN PGP PRIVATE KEY BLOCK-----",
         "-----BEGIN PGP SECRET SUBKEY BLOCK-----",
         "-----END PGP SECRET SUBKEY BLOCK-----"),
        (mid_public, "SAFE_BETWEEN_FIRST_AND_PUBLIC",
         "SAFE_BETWEEN_PUBLIC_AND_SECOND", "SAFE_BETWEEN_SECOND_AND_THIRD"),
        mid_public,
    ))

    # LF, CRLF, bare CR, adjacency and a malformed later block after a
    # previously valid private block.
    for name, newline in (("lf", "\n"), ("crlf", "\r\n"), ("bare-cr", "\r")):
        first = f"PGP_LINE_ENDING_{name.upper()}_FIRST_PRIVATE_SENTINEL"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----" + newline + first + newline
            + "-----END PGP PRIVATE KEY BLOCK-----" + newline
            + "SAFE_BETWEEN_LINE_ENDING_BLOCKS" + newline
            + "-----BEGIN PGP SECRET KEY BLOCK----" + newline
            + f"PGP_LINE_ENDING_{name.upper()}_MALFORMED_LATER_SENTINEL" + newline
        )
        cases.append(_case(
            "ordering-line-ending-" + name, body,
            (first, "-----BEGIN PGP SECRET KEY BLOCK----",
             f"PGP_LINE_ENDING_{name.upper()}_MALFORMED_LATER_SENTINEL"),
            ("SAFE_BETWEEN_LINE_ENDING_BLOCKS",),
        ))

    # A valid pair followed by safe text, plus a sequence of adjacent
    # independent private blocks with safe context between them.
    valid_first = "PGP_ORDER_VALID_FIRST_PRIVATE_SENTINEL"
    valid_second = "PGP_ORDER_VALID_SECOND_PRIVATE_SENTINEL"
    cases.append(_case(
        "ordering-adjacent-independent-private-blocks",
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + valid_first + "\n"
        "-----END PGP PRIVATE KEY BLOCK-----\nSAFE_CONTEXT_BETWEEN_VALID_BLOCKS\n"
        "-----BEGIN PGP SECRET KEY BLOCK-----\n" + valid_second + "\n"
        "-----END PGP SECRET KEY BLOCK-----\nSAFE_CONTEXT_AFTER_VALID_BLOCKS\n",
        (valid_first, valid_second, "-----BEGIN PGP PRIVATE KEY BLOCK-----",
         "-----BEGIN PGP SECRET KEY BLOCK-----"),
        ("SAFE_CONTEXT_BETWEEN_VALID_BLOCKS", "SAFE_CONTEXT_AFTER_VALID_BLOCKS"),
    ))

    return cases

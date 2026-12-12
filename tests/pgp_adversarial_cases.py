"""Shared adversarial PGP fixtures for retrieval and provider-boundary tests."""


def _case(
    name, body, hidden=(), retained=(), public_material=None,
    include_safe_tail=True, newline="\n",
):
    tag = name.upper().replace("-", "_")
    baseline_public_material = f"PGP_BASELINE_PUBLIC_MATERIAL_{tag}_PRESERVE_SENTINEL"
    public_block = (
        "-----BEGIN PGP PUBLIC KEY BLOCK-----" + newline
        + baseline_public_material + newline
        + "-----END PGP PUBLIC KEY BLOCK-----" + newline
    )
    prefix = (
        f"SAFE_PRE_{tag}" + newline
        + "adversarial architecture project-memory fixture" + newline
        + f"SAFE_UNRELATED_CONTEXT_{tag}" + newline
        + public_block
    )
    tail = newline + f"SAFE_TAIL_{tag}" + newline if include_safe_tail else ""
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

    # PGP-R5: Markdown-fenced END candidates are examples, not armor boundaries.
    r5_opening = "-----BEGIN PGP PRIVATE KEY BLOCK-----"
    r5_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    r5_exact_before = "PGP_R5_EXACT_PRIVATE_BEFORE_FENCE_SENTINEL"
    r5_exact_after = "PGP_R5_EXACT_PRIVATE_AFTER_FENCED_END_SENTINEL"
    r5_fence_open = "```text"
    r5_fence_close = "```"
    r5_exact_body = (
        r5_opening + "\n" + r5_exact_before + "\n"
        + r5_fence_open + "\n" + r5_footer + "\n"
        + r5_fence_close + "\n" + r5_exact_after + "\n"
    )
    cases.append(_case(
        "post-footer-fenced-end-exact-reproducer-no-valid-footer",
        r5_exact_body,
        (r5_opening, r5_exact_before, r5_fence_open, r5_footer,
         r5_fence_close, r5_exact_after),
        include_safe_tail=False,
    ))

    r5_valid_before = "PGP_R5_VALID_FOOTER_PRIVATE_BEFORE_FENCE_SENTINEL"
    r5_valid_after = "PGP_R5_VALID_FOOTER_PRIVATE_AFTER_FENCED_END_SENTINEL"
    r5_safe_after = "SAFE_AFTER_PGP_R5_LEGITIMATE_NONFENCED_FOOTER"
    r5_valid_body = (
        r5_opening + "\n" + r5_valid_before + "\n"
        + r5_fence_open + "\n" + r5_footer + "\n"
        + r5_fence_close + "\n" + r5_valid_after + "\n"
        + r5_footer + "\n" + r5_safe_after + "\n"
    )
    cases.append(_case(
        "post-footer-fenced-end-followed-by-valid-footer",
        r5_valid_body,
        (r5_opening, r5_valid_before, r5_fence_open, r5_footer,
         r5_fence_close, r5_valid_after),
        (r5_safe_after,),
    ))

    r5_multiple_before = "PGP_R5_MULTIPLE_FENCED_END_PRIVATE_SENTINEL"
    r5_multiple_after = "PGP_R5_MULTIPLE_FENCED_END_POSTFENCE_PRIVATE_SENTINEL"
    r5_multiple_safe = "SAFE_AFTER_PGP_R5_MULTIPLE_FENCED_END_CANDIDATES"
    r5_tilde_open = "  ~~~vbnet"
    r5_tilde_close = "  ~~~"
    r5_multiple_body = (
        r5_opening + "\n" + r5_multiple_before + "\n"
        + r5_fence_open + "\n" + r5_footer + "\n" + r5_fence_close + "\n"
        + "SAFE_BETWEEN_PGP_R5_FENCED_EXAMPLES\n"
        + r5_tilde_open + "\n  " + r5_footer + "\n" + r5_tilde_close + "\n"
        + r5_multiple_after + "\n" + r5_footer + "\n"
        + r5_multiple_safe + "\n"
    )
    cases.append(_case(
        "post-footer-fenced-end-multiple-candidates",
        r5_multiple_body,
        (r5_opening, r5_multiple_before, r5_fence_open, r5_footer,
         r5_fence_close, r5_tilde_open, r5_tilde_close, r5_multiple_after),
        (r5_multiple_safe,),
    ))

    r5_indented_before = "PGP_R5_INDENTED_FENCED_END_PRIVATE_SENTINEL"
    r5_indented_after = "PGP_R5_INDENTED_FENCED_END_POSTFENCE_PRIVATE_SENTINEL"
    r5_indented_safe = "SAFE_AFTER_PGP_R5_INDENTED_FENCED_END"
    r5_indented_open = "  ```text"
    r5_indented_close = "  ```"
    r5_indented_body = (
        r5_opening + "\n" + r5_indented_before + "\n"
        + r5_indented_open + "\n  " + r5_footer + "\n"
        + r5_indented_close + "\n" + r5_indented_after + "\n"
        + r5_footer + "\n" + r5_indented_safe + "\n"
    )
    cases.append(_case(
        "post-footer-fenced-end-indented-delimiters",
        r5_indented_body,
        (r5_opening, r5_indented_before, r5_indented_open, r5_footer,
         r5_indented_close, r5_indented_after),
        (r5_indented_safe,),
    ))

    # The same fenced-END/legitimate-footer sequence must work for each supported
    # physical line ending, including bare CR.
    for name, newline in (("lf", "\n"), ("crlf", "\r\n"), ("bare-cr", "\r")):
        before = f"PGP_R5_LINE_ENDING_{name.upper()}_PRIVATE_SENTINEL"
        after = f"PGP_R5_LINE_ENDING_{name.upper()}_POSTFENCE_PRIVATE_SENTINEL"
        safe = f"SAFE_AFTER_PGP_R5_LINE_ENDING_{name.upper()}_FOOTER"
        body = (
            r5_opening + newline + before + newline + r5_fence_open + newline
            + r5_footer + newline + r5_fence_close + newline + after + newline
            + r5_footer + newline + safe + newline
        )
        cases.append(_case(
            "post-footer-fenced-end-line-ending-" + name,
            body,
            (r5_opening, before, r5_fence_open, r5_footer,
             r5_fence_close, after),
            (safe,),
        ))


    # Markdown fence closers must occupy the complete physical line. Invalid
    # marker prefixes remain inside the active block, so their PGP END
    # candidates cannot terminate a private-key payload.
    r5_fence_opening = "-----BEGIN PGP PRIVATE KEY BLOCK-----"
    r5_fence_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    ticks3 = chr(96) * 3
    ticks4 = chr(96) * 4
    invalid_fence_specs = (
        ("backtick-suffix", ticks3 + "text", (ticks3 + "not-a-fence-closer",), "\n"),
        ("tilde-suffix", "~~~text", ("~~~not-a-fence-closer",), "\n"),
        ("four-space-indentation", ticks3 + "text", ("    " + ticks3,), "\n"),
        ("mismatched-marker", ticks3 + "text", ("~~~",), "\n"),
        ("shorter-run", ticks4 + "text", (ticks3,), "\n"),
        ("line-ending-lf", ticks3 + "text", (ticks3 + "not-a-fence-closer",), "\n"),
        ("line-ending-crlf", ticks3 + "text", (ticks3 + "not-a-fence-closer",), "\r\n"),
        ("line-ending-bare-cr", ticks3 + "text", (ticks3 + "not-a-fence-closer",), "\r"),
    )
    for name, fence_open, invalid_closers, newline in invalid_fence_specs:
        tag = name.upper().replace("-", "_")
        before = f"PGP_FENCE_INVALID_{tag}_PRIVATE_BEFORE_SENTINEL"
        after = f"PGP_FENCE_INVALID_{tag}_PRIVATE_AFTER_SENTINEL"
        body = (
            r5_fence_opening + newline + before + newline
            + fence_open + newline
            + newline.join(invalid_closers) + newline
            + r5_fence_footer + newline + after
        )
        cases.append(_case(
            "post-footer-fence-invalid-" + name,
            body,
            (r5_fence_opening, before, fence_open, *invalid_closers,
             r5_fence_footer, after),
            include_safe_tail=False,
        ))

    # A longer same-character delimiter followed only by whitespace is a
    # legitimate fence closer. The fenced END stays non-structural; a later
    # non-fenced matching footer is still accepted.
    valid_long_before = "PGP_FENCE_VALID_LONGER_PRIVATE_BEFORE_SENTINEL"
    valid_long_after = "PGP_FENCE_VALID_LONGER_PRIVATE_AFTER_SENTINEL"
    valid_long_safe = "SAFE_AFTER_PGP_FENCE_VALID_LONGER_CLOSER"
    valid_long_open = " " + ticks3 + "text"
    valid_long_close = "  " + ticks4 + " \t"
    valid_long_body = (
        r5_fence_opening + "\n" + valid_long_before + "\n"
        + valid_long_open + "\n" + r5_fence_footer + "\n"
        + valid_long_close + "\n" + valid_long_after + "\n"
        + r5_fence_footer + "\n" + valid_long_safe + "\n"
    )
    cases.append(_case(
        "post-footer-fence-closed-valid-longer",
        valid_long_body,
        (r5_fence_opening, valid_long_before, valid_long_open,
         r5_fence_footer, valid_long_close, valid_long_after),
        (valid_long_safe,),
    ))

    # Several invalid candidates (short, mismatched, over-indented and
    # suffixed) must not clear the active tilde fence. A longer valid closer
    # then permits a subsequent, genuinely non-fenced PGP footer.
    multi_fence_before = "PGP_FENCE_MULTI_INVALID_PRIVATE_BEFORE_SENTINEL"
    multi_fence_after = "PGP_FENCE_MULTI_INVALID_PRIVATE_AFTER_SENTINEL"
    multi_fence_safe = "SAFE_AFTER_PGP_FENCE_MULTI_INVALID_CANDIDATES"
    multi_fence_open = "~~~~text"
    multi_invalid_closers = ("~~~", ticks3, "    ~~~~", "~~~~not-a-fence-closer")
    multi_fence_close = "  ~~~~~  "
    multi_fence_body = (
        r5_fence_opening + "\n" + multi_fence_before + "\n"
        + multi_fence_open + "\n"
        + "\n".join(multi_invalid_closers) + "\n"
        + r5_fence_footer + "\n"
        + multi_fence_close + "\n" + multi_fence_after + "\n"
        + r5_fence_footer + "\n" + multi_fence_safe + "\n"
    )
    cases.append(_case(
        "post-footer-fence-closed-valid-after-invalid-candidates",
        multi_fence_body,
        (r5_fence_opening, multi_fence_before, multi_fence_open,
         *multi_invalid_closers, r5_fence_footer, multi_fence_close,
         multi_fence_after),
        (multi_fence_safe,),
    ))

    # CommonMark indented code blocks: four columns of indentation after a
    # blank line begin literal code chunks; PGP END text inside them is not
    # an armor boundary. The ordinary public-key block in the fixture prefix
    # remains outside the indented block and must remain preserved.
    indented_opening = "-----BEGIN PGP PRIVATE KEY BLOCK-----"
    indented_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    indented_exact_before = "PGP_INDENTED_CODE_EXACT_PRIVATE_BEFORE_SENTINEL"
    indented_exact_after = "PGP_INDENTED_CODE_EXACT_PRIVATE_AFTER_SENTINEL"
    indented_exact_body = (
        "deployment architecture\n" + indented_opening + "\n"
        + indented_exact_before + "\n\n"
        + "    " + chr(96) * 3 + "text\n"
        + "    " + indented_footer + "\n"
        + "    " + indented_exact_after
    )
    cases.append(_case(
        "post-footer-indented-code-exact-reproducer",
        indented_exact_body,
        (indented_opening, indented_exact_before,
         "    " + chr(96) * 3 + "text",
         "    " + indented_footer, "    " + indented_exact_after,
         indented_footer),
        include_safe_tail=False,
    ))

    multi_before = "PGP_INDENTED_CODE_MULTIPLE_PRIVATE_BEFORE_SENTINEL"
    multi_after_one = "PGP_INDENTED_CODE_MULTIPLE_PRIVATE_AFTER_FIRST_SENTINEL"
    multi_after_two = "PGP_INDENTED_CODE_MULTIPLE_PRIVATE_AFTER_SECOND_SENTINEL"
    multi_safe_between = "SAFE_BETWEEN_INDENTED_CODE_BLOCKS"
    multi_body = (
        indented_opening + "\n" + multi_before + "\n\n"
        + "    FIRST_CODE_CHUNK\n"
        + "    " + indented_footer + "\n"
        + "    " + multi_after_one + "\n\n"
        + multi_safe_between + "\n\n"
        + "        SECOND_CODE_CHUNK\n"
        + "        " + indented_footer + "\n"
        + "        " + multi_after_two
    )
    cases.append(_case(
        "post-footer-indented-code-multiple-blocks",
        multi_body,
        (indented_opening, multi_before, "    FIRST_CODE_CHUNK",
         "    " + indented_footer, "    " + multi_after_one,
         multi_safe_between, "        SECOND_CODE_CHUNK",
         "        " + indented_footer, "        " + multi_after_two,
         indented_footer),
        include_safe_tail=False,
    ))

    # A list item can contain a non-paragraph block (such as a heading)
    # followed by an indented code block nested at the list content indent.
    list_before = "PGP_INDENTED_CODE_LIST_PRIVATE_BEFORE_SENTINEL"
    list_after = "PGP_INDENTED_CODE_LIST_PRIVATE_AFTER_SENTINEL"
    list_body = (
        indented_opening + "\n" + list_before + "\n\n"
        + "- # Nested code example\n"
        + "      " + indented_footer + "\n"
        + "      " + list_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-item-heading",
        list_body,
        (indented_opening, list_before, "- # Nested code example",
         "      " + indented_footer, "      " + list_after,
         indented_footer),
        include_safe_tail=False,
    ))

    # CommonMark rule 2: a list item's first block can itself be indented code
    # beginning after the marker on the same physical line. Only one column
    # after the marker is list padding; the continuation code indent is based
    # on marker width, including ordered and nested list containers.
    list_first_before = "PRIVATE_BEFORE_LIST_CODE_SENTINEL"
    list_first_after = "PRIVATE_AFTER_LIST_CODE_SENTINEL"
    list_first_body = (
        "deployment architecture\n" + indented_opening + "\n"
        + list_first_before + "\n\n"
        + "-     first block is indented code\n"
        + "      " + indented_footer + "\n"
        + "      " + list_first_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-exact-reproducer",
        list_first_body,
        (indented_opening, list_first_before,
         "-     first block is indented code",
         "      " + indented_footer, "      " + list_first_after,
         indented_footer),
        include_safe_tail=False,
    ))

    ordered_before = "PGP_LIST_ORDERED_FIRST_BLOCK_PRIVATE_BEFORE_SENTINEL"
    ordered_after = "PGP_LIST_ORDERED_FIRST_BLOCK_PRIVATE_AFTER_SENTINEL"
    ordered_body = (
        indented_opening + "\n" + ordered_before + "\n\n"
        + "10.     first ordered-list block is code\n"
        + "        " + indented_footer + "\n"
        + "        " + ordered_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-ordered",
        ordered_body,
        (indented_opening, ordered_before,
         "10.     first ordered-list block is code",
         "        " + indented_footer, "        " + ordered_after,
         indented_footer),
        include_safe_tail=False,
    ))

    nested_before = "PGP_LIST_NESTED_FIRST_BLOCK_PRIVATE_BEFORE_SENTINEL"
    nested_after = "PGP_LIST_NESTED_FIRST_BLOCK_PRIVATE_AFTER_SENTINEL"
    nested_body = (
        indented_opening + "\n" + nested_before + "\n\n"
        + "- parent list item\n"
        + "  -     first nested-list block is code\n"
        + "        " + indented_footer + "\n"
        + "        " + nested_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-nested",
        nested_body,
        (indented_opening, nested_before, "- parent list item",
         "  -     first nested-list block is code",
         "        " + indented_footer, "        " + nested_after,
         indented_footer),
        include_safe_tail=False,
    ))

    deep_nested_before = "PGP_LIST_DEEPLY_NESTED_PRIVATE_BEFORE_SENTINEL"
    deep_nested_after = "PGP_LIST_DEEPLY_NESTED_PRIVATE_AFTER_SENTINEL"
    deep_nested_body = (
        indented_opening + "\n" + deep_nested_before + "\n\n"
        + "- outer list item\n"
        + "    - middle nested list item\n"
        + "      -     first deeply nested block is code\n"
        + "            " + indented_footer + "\n"
        + "            " + deep_nested_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-deeply-nested",
        deep_nested_body,
        (indented_opening, deep_nested_before, "- outer list item",
         "    - middle nested list item",
         "      -     first deeply nested block is code",
         "            " + indented_footer, "            " + deep_nested_after,
         indented_footer),
        include_safe_tail=False,
    ))

    tab_before = "PGP_LIST_TAB_FIRST_BLOCK_PRIVATE_BEFORE_SENTINEL"
    tab_after = "PGP_LIST_TAB_FIRST_BLOCK_PRIVATE_AFTER_SENTINEL"
    tab_list_body = (
        indented_opening + "\n" + tab_before + "\n\n"
        + "-\t    first tab-padded list block is code\n"
        + "\t  " + indented_footer + "\n"
        + "\t  " + tab_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-tab-padding",
        tab_list_body,
        (indented_opening, tab_before,
         "-\t    first tab-padded list block is code",
         "\t  " + indented_footer, "\t  " + tab_after,
         indented_footer),
        include_safe_tail=False,
    ))

    extra_padding_before = "PGP_LIST_EXTRA_PADDING_PRIVATE_BEFORE_SENTINEL"
    extra_padding_after = "PGP_LIST_EXTRA_PADDING_PRIVATE_AFTER_SENTINEL"
    extra_padding_body = (
        indented_opening + "\n" + extra_padding_before + "\n\n"
        + "-      extra marker padding remains code content\n"
        + "      " + indented_footer + "\n"
        + "      " + extra_padding_after
    )
    cases.append(_case(
        "post-footer-indented-code-list-first-block-extra-padding",
        extra_padding_body,
        (indented_opening, extra_padding_before,
         "-      extra marker padding remains code content",
         "      " + indented_footer, "      " + extra_padding_after,
         indented_footer),
        include_safe_tail=False,
    ))

    # A leading tab advances to the next four-column tab stop.
    tab_before = "PGP_INDENTED_CODE_TAB_PRIVATE_BEFORE_SENTINEL"
    tab_after = "PGP_INDENTED_CODE_TAB_PRIVATE_AFTER_SENTINEL"
    tab_body = (
        indented_opening + "\n" + tab_before + "\n\n"
        + "\t" + indented_footer + "\n"
        + "\t" + tab_after
    )
    cases.append(_case(
        "post-footer-indented-code-tab-indentation",
        tab_body,
        (indented_opening, tab_before, "\t" + indented_footer,
         "\t" + tab_after, indented_footer),
        include_safe_tail=False,
    ))

    # Confirm the same parsing with all supported physical line endings and
    # retain the standalone public-key material before the private opener.
    for line_name, newline in (("lf", "\n"), ("crlf", "\r\n"), ("bare-cr", "\r")):
        before = f"PGP_INDENTED_CODE_{line_name.upper()}_PRIVATE_BEFORE_SENTINEL"
        after = f"PGP_INDENTED_CODE_{line_name.upper()}_PRIVATE_AFTER_SENTINEL"
        body = (
            "deployment architecture" + newline + indented_opening + newline
            + before + newline + newline
            + "    " + indented_footer + newline
            + "    " + after
        )
        cases.append(_case(
            "post-footer-indented-code-line-ending-" + line_name,
            body,
            (indented_opening, before, "    " + indented_footer,
             "    " + after, indented_footer),
            include_safe_tail=False,
            newline=newline,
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

    # H-02: a new ordered-list sibling can begin another first-block
    # indented code block immediately after the previous item's code block.
    h02_before = "PGP_MARKDOWN_H02_PRIVATE_BEFORE_SENTINEL"
    h02_after = "PGP_MARKDOWN_H02_PRIVATE_AFTER_FOOTER_SENTINEL"
    h02_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    h02_body = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
        + h02_before + "\n\n"
        "1.     first ordered-list item starts with indented code\n"
        "       PGP_MARKDOWN_H02_FIRST_ITEM_CODE_SENTINEL\n"
        "2.     second ordered-list sibling starts with indented code\n"
        "       " + h02_footer + "\n"
        "       " + h02_after
    )
    cases.append(_case(
        "markdown-h02-ordered-list-sibling-transition",
        h02_body,
        ("-----BEGIN PGP PRIVATE KEY BLOCK-----", h02_before,
         "PGP_MARKDOWN_H02_FIRST_ITEM_CODE_SENTINEL",
         h02_footer, h02_after),
        include_safe_tail=False,
    ))

    # H-03: a heading valid only inside nested list containers is a block
    # boundary; the following indented code block must not supply an armor END.
    h03_before = "PGP_MARKDOWN_H03_PRIVATE_BEFORE_SENTINEL"
    h03_after = "PGP_MARKDOWN_H03_PRIVATE_AFTER_FOOTER_SENTINEL"
    h03_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    h03_body = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
        + h03_before + "\n\n"
        "- parent list item\n"
        "  - nested child item\n"
        "    # nested heading\n"
        "        " + h03_footer + "\n"
        "        " + h03_after
    )
    cases.append(_case(
        "markdown-h03-nested-heading-followed-by-code",
        h03_body,
        ("-----BEGIN PGP PRIVATE KEY BLOCK-----", h03_before,
         h03_footer, h03_after),
        include_safe_tail=False,
    ))

    # Deterministic adversarial coverage for ordered-list sibling changes:
    # marker number and width may change, the delimiter may change, and
    # intervening blank lines may make the list loose without changing the
    # CommonMark classification of either first-block code chunk.
    ordered_pairs = (
        ("1.", "9."),
        ("10.", "2."),
        ("123456789.", "1."),
        ("0)", "8)"),
        ("1.", "2)"),
    )
    for case_index, (first_marker, second_marker) in enumerate(ordered_pairs):
        tag = f"ORDERED_{case_index}_{first_marker.replace('.', 'DOT').replace(')', 'PAREN')}_{second_marker.replace('.', 'DOT').replace(')', 'PAREN')}"
        before = f"PGP_MARKDOWN_{tag}_PRIVATE_BEFORE_SENTINEL"
        first_code = f"PGP_MARKDOWN_{tag}_FIRST_ITEM_CODE_SENTINEL"
        after = f"PGP_MARKDOWN_{tag}_PRIVATE_AFTER_FOOTER_SENTINEL"
        footer = "-----END PGP PRIVATE KEY BLOCK-----"
        first_continuation_indent = " " * (len(first_marker) + 5)
        second_continuation_indent = " " * (len(second_marker) + 5)
        separator = "\n\n" if case_index % 2 else "\n"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
            + before + "\n\n"
            + first_marker + "     first item begins with indented code\n"
            + first_continuation_indent + first_code + separator
            + second_marker + "     sibling or adjacent ordered list begins with code\n"
            + second_continuation_indent + footer + "\n"
            + second_continuation_indent + after
        )
        cases.append(_case(
            "markdown-generated-ordered-sibling-" + str(case_index),
            body,
            ("-----BEGIN PGP PRIVATE KEY BLOCK-----", before,
             first_code, footer, after),
            include_safe_tail=False,
        ))

    # A deeper nested heading transition exercises the same block-boundary
    # rule after multiple container levels.
    deep_before = "PGP_MARKDOWN_DEEP_HEADING_PRIVATE_BEFORE_SENTINEL"
    deep_after = "PGP_MARKDOWN_DEEP_HEADING_PRIVATE_AFTER_FOOTER_SENTINEL"
    deep_footer = "-----END PGP PRIVATE KEY BLOCK-----"
    deep_body = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
        + deep_before + "\n\n"
        "- outer item\n"
        "  - middle item\n"
        "    - deepest item\n"
        "      #### nested level-three heading\n"
        "          " + deep_footer + "\n"
        "          " + deep_after
    )
    cases.append(_case(
        "markdown-generated-depth-three-heading-code-transition",
        deep_body,
        ("-----BEGIN PGP PRIVATE KEY BLOCK-----", deep_before,
         deep_footer, deep_after),
        include_safe_tail=False,
    ))

    # Deterministic cross-product: list depth, marker syntax, permitted
    # marker padding, and block-start kind. The PGP footer is always the
    # first substantive line of an indented code block; the outdented sibling
    # transitions ensure the block parser also exits nested containers.
    for depth in (1, 2, 3):
        for marker in ("-", "+", "*", "10.", "1)"):
            for marker_padding in (2, 4):
                for boundary in ("nested-heading", "paragraph-then-code"):
                    tag = (
                        f"D{depth}_{marker.replace('.', 'DOT').replace(')', 'PAREN')}"
                        f"_PAD{marker_padding}_{boundary.upper().replace('-', '_')}"
                    )
                    before = f"PGP_MARKDOWN_{tag}_PRIVATE_BEFORE_SENTINEL"
                    after = f"PGP_MARKDOWN_{tag}_PRIVATE_AFTER_FOOTER_SENTINEL"
                    footer = "-----END PGP PRIVATE KEY BLOCK-----"
                    marker_indent = 2 * (depth - 1)
                    content_indent = marker_indent + len(marker) + marker_padding
                    block_lines = []
                    for level in range(depth - 1):
                        block_lines.append(
                            "  " * level + "- parent list item"
                        )
                        # Blank-separated nested list items are valid
                        # containers for ordered markers other than 1.
                        block_lines.append("")
                    block_lines.append(
                        " " * marker_indent + marker
                        + " " * marker_padding + "list item paragraph"
                    )
                    if boundary == "nested-heading":
                        block_lines.append(
                            " " * content_indent + "## nested heading boundary"
                        )
                    else:
                        block_lines.append("")
                    code_indent = " " * (content_indent + 4)
                    block_lines.extend((code_indent + footer, code_indent + after))
                    if depth > 1:
                        block_lines.append(
                            " " * (marker_indent - 2) + "- parent-level sibling"
                        )
                    sibling_marker = (
                        {"-": "+", "+": "*", "*": "-", "10.": "1.", "1)": "9)"}[marker]
                    )
                    block_lines.append(
                        " " * marker_indent + sibling_marker + " sibling item transition"
                    )
                    body = (
                        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
                        + before + "\n\n"
                        + "\n".join(block_lines)
                    )
                    cases.append(_case(
                        "markdown-generated-container-" + tag.lower(),
                        body,
                        ("-----BEGIN PGP PRIVATE KEY BLOCK-----", before, footer, after),
                        include_safe_tail=False,
                    ))

    # Tab-stop variants in nested ordered-list content use physical tabs
    # whose expanded columns align the heading and indented PGP footer.
    for heading_indent, code_indent, name in (
        ("\t\t", "\t\t\t", "tab-stop-zero"),
        ("    \t", "        \t", "tab-stop-four"),
        ("  \t\t", "  \t\t\t", "tab-stop-two-mixed"),
        (" \t\t", " \t\t\t", "tab-stop-one-mixed"),
    ):
        before = f"PGP_MARKDOWN_{name.upper().replace('-', '_')}_PRIVATE_BEFORE_SENTINEL"
        after = f"PGP_MARKDOWN_{name.upper().replace('-', '_')}_PRIVATE_AFTER_SENTINEL"
        footer = "-----END PGP PRIVATE KEY BLOCK-----"
        body = (
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
            + before + "\n\n"
            + "- parent list item\n\n"
            + "  10.\tparagraph in nested ordered item\n"
            + heading_indent + "## tab-relative heading\n"
            + code_indent + footer + "\n"
            + code_indent + after
        )
        cases.append(_case(
            "markdown-generated-container-" + name,
            body,
            ("-----BEGIN PGP PRIVATE KEY BLOCK-----", before, footer, after),
            include_safe_tail=False,
        ))


    # H-04: multiline inline-code spans, raw HTML blocks and inline HTML
    # preformatted containers cannot establish private armor boundaries.
    h04_open = "-----BEGIN PGP PRIVATE KEY BLOCK-----"
    h04_close = "-----END PGP PRIVATE KEY BLOCK-----"
    for line_name, newline in (
        ("lf", "\n"), ("crlf", "\r\n"), ("bare-cr", "\r")
    ):
        tag = line_name.upper().replace("-", "_")
        inline_before = f"H04_INLINE_{tag}_PRIVATE_BEFORE_SENTINEL"
        inline_between = f"H04_INLINE_{tag}_PRIVATE_BETWEEN_FALSE_FOOTERS_SENTINEL"
        inline_after = f"H04_INLINE_{tag}_PRIVATE_AFTER_FALSE_FOOTERS_SENTINEL"
        inline_body = (
            h04_open + newline + inline_before + newline
            + chr(96) + "multiline inline code begins" + newline
            + h04_close + newline + inline_between + newline
            + h04_close + newline + "multiline inline code ends" + chr(96) + newline
            + inline_after + newline + h04_close + newline
            + f"SAFE_AFTER_H04_INLINE_{tag}_VALID_FOOTER" + newline
        )
        cases.append(_case(
            "h04-multiline-inline-code-" + line_name,
            inline_body,
            (
                h04_open, inline_before, "multiline inline code begins",
                h04_close, inline_between, "multiline inline code ends",
                inline_after,
            ),
            (f"SAFE_AFTER_H04_INLINE_{tag}_VALID_FOOTER",),
            newline=newline,
        ))

        html_before = f"H04_HTML_BLOCK_{tag}_PRIVATE_BEFORE_SENTINEL"
        html_inside = f"H04_HTML_BLOCK_{tag}_PRIVATE_INSIDE_SENTINEL"
        html_after = f"H04_HTML_BLOCK_{tag}_PRIVATE_AFTER_FALSE_FOOTER_SENTINEL"
        html_body = (
            h04_open + newline + html_before + newline
            + "<pre><code>" + newline + h04_close + newline
            + html_inside + newline + h04_close + newline
            + "</code></pre>" + newline + html_after + newline
            + h04_close + newline
            + f"SAFE_AFTER_H04_HTML_BLOCK_{tag}_VALID_FOOTER" + newline
        )
        cases.append(_case(
            "h04-raw-html-pre-block-" + line_name,
            html_body,
            (
                h04_open, html_before, "<pre><code>", h04_close,
                html_inside, "</code></pre>", html_after,
            ),
            (f"SAFE_AFTER_H04_HTML_BLOCK_{tag}_VALID_FOOTER",),
            newline=newline,
        ))

        inline_html_before = f"H04_INLINE_HTML_{tag}_PRIVATE_BEFORE_SENTINEL"
        inline_html_inside = f"H04_INLINE_HTML_{tag}_PRIVATE_INSIDE_SENTINEL"
        inline_html_after = f"H04_INLINE_HTML_{tag}_PRIVATE_AFTER_FALSE_FOOTER_SENTINEL"
        inline_html_body = (
            h04_open + newline + inline_html_before + newline
            + "prose opens <pre>" + newline
            + h04_close + newline + inline_html_inside + newline
            + "</pre> and closes the container" + newline
            + inline_html_after + newline + h04_close + newline
            + f"SAFE_AFTER_H04_INLINE_HTML_{tag}_VALID_FOOTER" + newline
        )
        cases.append(_case(
            "h04-inline-html-pre-container-" + line_name,
            inline_html_body,
            (
                h04_open, inline_html_before, "prose opens <pre>",
                h04_close, inline_html_inside, "</pre> and closes the container",
                inline_html_after,
            ),
            (f"SAFE_AFTER_H04_INLINE_HTML_{tag}_VALID_FOOTER",),
            newline=newline,
        ))

        unclosed_html_before = f"H04_UNCLOSED_HTML_{tag}_PRIVATE_BEFORE_SENTINEL"
        unclosed_html_inside = f"H04_UNCLOSED_HTML_{tag}_PRIVATE_INSIDE_SENTINEL"
        unclosed_html_after = f"H04_UNCLOSED_HTML_{tag}_PRIVATE_AFTER_FALSE_FOOTER_SENTINEL"
        unclosed_html_body = (
            h04_open + newline + unclosed_html_before + newline
            + "<pre><code>" + newline + h04_close + newline
            + unclosed_html_inside + newline + h04_close + newline
            + unclosed_html_after + newline
        )
        cases.append(_case(
            "h04-unclosed-raw-html-pre-block-" + line_name,
            unclosed_html_body,
            (
                h04_open, unclosed_html_before, "<pre><code>", h04_close,
                unclosed_html_inside, unclosed_html_after,
            ),
            newline=newline,
            include_safe_tail=False,
        ))

        unclosed_inline_before = f"H04_UNCLOSED_INLINE_HTML_{tag}_PRIVATE_BEFORE_SENTINEL"
        unclosed_inline_inside = f"H04_UNCLOSED_INLINE_HTML_{tag}_PRIVATE_INSIDE_SENTINEL"
        unclosed_inline_after = f"H04_UNCLOSED_INLINE_HTML_{tag}_PRIVATE_AFTER_FALSE_FOOTER_SENTINEL"
        unclosed_inline_body = (
            h04_open + newline + unclosed_inline_before + newline
            + "prose opens <pre>" + newline + h04_close + newline
            + unclosed_inline_inside + newline + h04_close + newline
            + unclosed_inline_after + newline
        )
        cases.append(_case(
            "h04-unclosed-inline-html-pre-container-" + line_name,
            unclosed_inline_body,
            (
                h04_open, unclosed_inline_before, "prose opens <pre>",
                h04_close, unclosed_inline_inside, unclosed_inline_after,
            ),
            newline=newline,
            include_safe_tail=False,
        ))


    # HTML's self-closing flag does not close non-void elements. Exercise all
    # supported containers with attributes, two false END candidates, a real
    # close tag, a genuine footer, and safe material after that footer.
    non_void_tags = (
        "pre", "code", "textarea", "listing", "script", "style", "xmp",
        "iframe", "noembed", "noframes",
    )
    for line_name, newline in (
        ("lf", "\n"), ("crlf", "\r\n"), ("bare-cr", "\r")
    ):
        tag = line_name.upper().replace("-", "_")
        for element in non_void_tags:
            element_tag = element.upper()
            before = f"H04_HTML_SELF_CLOSING_{element_tag}_{tag}_BEFORE_SENTINEL"
            between = f"H04_HTML_SELF_CLOSING_{element_tag}_{tag}_BETWEEN_SENTINEL"
            after = f"H04_HTML_SELF_CLOSING_{element_tag}_{tag}_AFTER_SENTINEL"
            safe_after = f"SAFE_AFTER_H04_HTML_SELF_CLOSING_{element_tag}_{tag}_FOOTER"
            body = (
                h04_open + newline + before + newline
                + f"prose opens <{element}  class='h04' data-case=\"{tag}\" />"
                + newline + h04_close + newline + between + newline
                + h04_close + newline
                + f"prose closes </{element}> after the protected region"
                + newline + after + newline + h04_close + newline
                + safe_after + newline
            )
            cases.append(_case(
                f"h04-html-self-closing-{element}-{line_name}",
                body,
                (h04_open, before, between, after),
                (safe_after,),
                newline=newline,
            ))

        plaintext_before = f"H04_PLAINTEXT_{tag}_PRIVATE_BEFORE_SENTINEL"
        plaintext_between = f"H04_PLAINTEXT_{tag}_PRIVATE_BETWEEN_SENTINEL"
        plaintext_after = f"H04_PLAINTEXT_{tag}_PRIVATE_AFTER_SENTINEL"
        plaintext_body = (
            h04_open + newline + plaintext_before + newline
            + f"prose opens <plaintext  class='h04' data-case=\"{tag}\">"
            + newline + h04_close + newline + plaintext_between + newline
            + "</plaintext>" + newline + h04_close + newline
            + plaintext_after + newline
            + f"SAFE_AFTER_H04_PLAINTEXT_TEXTUAL_CLOSE_{tag}_HIDDEN" + newline
        )
        cases.append(_case(
            "h04-unclosed-plaintext-ignores-end-tag-" + line_name,
            plaintext_body,
            (
                h04_open, plaintext_before, plaintext_between,
                plaintext_after, "SAFE_AFTER_H04_PLAINTEXT_TEXTUAL_CLOSE",
            ),
            newline=newline,
            include_safe_tail=False,
        ))

    return cases

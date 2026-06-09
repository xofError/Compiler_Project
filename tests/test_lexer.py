import io
import unittest
from contextlib import redirect_stdout

from src.lexer import Lexer, print_plain


def lex(source):
    tokens, errors = Lexer(source).tokenize()
    return tokens, errors


class LexerRegressionTests(unittest.TestCase):
    def test_comment_start_wins_before_lt_and_slash(self):
        tokens, errors = lex("x </ ignored /> / y < z")

        self.assertEqual(errors, [])
        self.assertEqual(
            [(token.type, token.value) for token in tokens],
            [
                ("IDENT", "x"),
                ("SLASH", "/"),
                ("IDENT", "y"),
                ("LT", "<"),
                ("IDENT", "z"),
                ("EOF", ""),
            ],
        )

    def test_nested_comment_depth_three_or_more(self):
        tokens, errors = lex("a </ one </ two </ three /> two /> one /> b")

        self.assertEqual(errors, [])
        self.assertEqual(
            [(token.type, token.value) for token in tokens],
            [("IDENT", "a"), ("IDENT", "b"), ("EOF", "")],
        )

    def test_adjacent_double_brackets_remain_two_single_brackets(self):
        tokens, errors = lex("arr[[1,2]];")

        self.assertEqual(errors, [])
        self.assertEqual(
            [(token.type, token.value) for token in tokens],
            [
                ("IDENT", "arr"),
                ("LBRACKET", "["),
                ("LBRACKET", "["),
                ("NUMBER", "1"),
                ("COMMA", ","),
                ("NUMBER", "2"),
                ("RBRACKET", "]"),
                ("RBRACKET", "]"),
                ("SEMI", ";"),
                ("EOF", ""),
            ],
        )

    def test_arrow_wins_before_assign_and_gt(self):
        tokens, errors = lex("funk <int> f() => RETURN 1;")

        self.assertEqual(errors, [])
        self.assertIn(("ARROW", "=>"), [(token.type, token.value) for token in tokens])
        self.assertNotIn(("ASSIGN", "="), [(token.type, token.value) for token in tokens])

    def test_unterminated_string_reports_start_line_and_column(self):
        tokens, errors = lex("first\n  \"unterminated\nnext")

        self.assertEqual(tokens, [tokens[0], tokens[-1]])
        self.assertEqual(errors, ["ERROR at line 2, column 3: unterminated string literal"])

    def test_unclosed_comment_reports_start_line_and_column(self):
        tokens, errors = lex("ok\n  </ unclosed")

        self.assertEqual([(token.type, token.value) for token in tokens], [("IDENT", "ok"), ("EOF", "")])
        self.assertEqual(errors, ["ERROR at line 2, column 3: unclosed comment"])

    def test_plain_output_header_matches_required_format(self):
        tokens, errors = lex("x")
        self.assertEqual(errors, [])

        output = io.StringIO()
        with redirect_stdout(output):
            print_plain(tokens)

        self.assertEqual(output.getvalue().splitlines()[0], "Line | Column | Token | Value")


if __name__ == "__main__":
    unittest.main()

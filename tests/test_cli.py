import app.cli as cli


def test_cli_handles_invalid_inputs_and_deposit(
    wallet_db,
    monkeypatch,
    capsys,
):
    monkeypatch.setattr(cli, "get_connection", wallet_db["connect"])

    responses = iter([
        "99",      # Invalid menu option
        "3",       # Deposit
        "abc",     # Invalid numeric ID
        "3",       # Deposit
        "1",       # Account ID 1
        "10.123",  # Too many decimal places
        "3",       # Deposit
        "1",       # Account ID 1
        "25.50",   # Valid ₹25.50 -> 2550 paise
        "0",       # Exit
    ])

    monkeypatch.setattr("builtins.input", lambda _: next(responses))

    cli.run_cli()

    output = capsys.readouterr().out
    assert "Invalid choice" in output
    assert "Please enter a valid numeric ID." in output
    assert "at most two decimal places" in output
    assert "Deposit successful. New balance: ₹125.50" in output
    assert "Thank you for using WalletWise." in output


def test_cli_exits_cleanly_on_eof(wallet_db, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_connection", wallet_db["connect"])

    def raise_eof(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", raise_eof)

    cli.run_cli()

    output = capsys.readouterr().out
    assert "Operation cancelled." in output

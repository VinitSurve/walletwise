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


def test_cli_customer_and_account_crud(wallet_db, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_connection", wallet_db["connect"])

    responses = iter([
        "10",                  # Register Customer
        "Kiran Rao",           # Name
        "kiran@example.com",   # Email
        "9811122233",          # Phone
        "11",                  # Create Wallet Account
        "1",                   # Customer ID 1
        "1",                   # SAVINGS
        "",                    # 0 opening balance
        "12",                  # Update Customer Details
        "1",                   # Customer ID 1
        "Kiran R.",            # Updated name
        "",                    # Keep email
        "",                    # Keep phone
        "13",                  # Update Account Status
        "3",                   # Newly created Account ID 3
        "2",                   # FROZEN
        "15",                  # Delete Unused Account
        "3",                   # Account ID 3 (0 balance, 0 txns)
        "14",                  # Delete Unused Customer
        "1",                   # Customer ID 1 (now unlinked)
        "0",                   # Exit
    ])

    monkeypatch.setattr("builtins.input", lambda _: next(responses))

    cli.run_cli()

    output = capsys.readouterr().out
    assert "Customer registered successfully. Customer ID: 1" in output
    assert "Account created successfully. Account ID: 3" in output
    assert "Customer details updated successfully." in output
    assert "Account status updated to FROZEN." in output
    assert "Account deleted successfully." in output
    assert "Customer deleted successfully." in output

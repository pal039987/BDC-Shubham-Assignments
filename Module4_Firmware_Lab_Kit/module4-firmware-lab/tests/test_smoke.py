def test_simulated_board_answers(link):
    """The simulated board is running and the link can read from it."""
    assert link.read_celsius() == 23.5

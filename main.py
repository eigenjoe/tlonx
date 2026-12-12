from orderbook.order_book import OrderBook, Side

# MOCK_ORDERS: list[tuple[str, int, int]]
#   (side, quantity, price_in_cents), in arrival order
MOCK_ORDERS = [
    # Build the book: nothing crosses yet
    ("Buy", 100, 10000),  # 1  bid 100.00
    ("Buy", 50, 10005),  # 2  bid 100.05, new best bid
    ("Sell", 80, 10020),  # 3  ask 100.20
    ("Sell", 40, 10015),  # 4  ask 100.15, new best ask
    ("Buy", 30, 10005),  # 5  joins 100.05 behind order 2
    ("Sell", 60, 10010),  # 6  ask 100.10, new best ask
    # Aggressive orders that cross
    ("Buy", 70, 10015),  # 7  takes 60 @ 100.10, then 10 @ 100.15
    ("Sell", 200, 10000),  # 8  takes 50 + 30 @ 100.05, then 100 @ 100.00, rests 20
    ("Buy", 25, 9990),  # 9  bid 99.90, below the ask: rests
    ("Sell", 30, 10025),  # 10 ask 100.25: rests
    ("Buy", 120, 10025),  # 11 sweeps: 20 @ 100.00, 30 @ 100.15, 70 @ 100.20
    ("Sell", 10, 9995),  # 12 ask 99.95, above best bid 99.90: rests
]


def dollars(cents):
    return "none" if cents is None else f"{cents / 100:.2f}"


def main():
    book = OrderBook("AAPL")
    all_fills = []

    for i, (side, qty, price) in enumerate(MOCK_ORDERS, start=1):
        (order_id, trades, remaining) = book.add_order(Side(side), qty, price)
        fills = [f"{t.quantity} @ {t.price_in_cents / 100:.2f}" for t in trades]
        if fills:
            all_fills.append(fills)

        print(
            f"#{i:>2} {side:<4} {qty:>3} @ {price / 100:.2f} -> "
            f"fills: {(fills or 'none')} | "
            f"bid {dollars(book.best_bid())} - ask {dollars(book.best_ask())}"
        )
    print("""****************************************************************""")
    print("Fills of the Trading Session: ")
    for fill in all_fills:
        print(fill)


if __name__ == "__main__":
    main()

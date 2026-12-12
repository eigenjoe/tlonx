import heapq
import uuid
from dataclasses import dataclass, field, fields
from decimal import Decimal
from enum import Enum


class OrderNotFoundError(ValueError):
    pass


class Side(Enum):
    Buy = "Buy"
    Sell = "Sell"



@dataclass(frozen=True)
class Trade:
    resting_id: uuid.UUID
    incoming_id: uuid.UUID
    price_in_cents: int  # the resting order's price
    quantity: int

    def __iter__(self):
        for f in fields(self):
            yield getattr(self, f.name)


@dataclass
class Order:
    quantity: int
    price_in_cents: int
    side: Side
    seq: int
    order_id: uuid.UUID = field(default_factory=uuid.uuid7)

    @property
    def price(self) -> Decimal:
        return Decimal(self.price_in_cents) / 100


@dataclass(frozen=True)
class AddResult:
    order_id: uuid.UUID
    trades: list[Trade]
    remaining: int

    def __iter__(self):
        for f in fields(self):
            yield getattr(self, f.name)


class OrderBook:
    def __init__(self, symbol) -> None:
        self.symbol: str = symbol
        self.orders = {}
        self._bids = []
        self._asks = []
        self.next_seq = 1

    def _crosses(self, order: Order):
        if order.side == Side.Buy:
            curr_best_ask = self.best_ask()
            return curr_best_ask is not None and order.price_in_cents >= curr_best_ask
        else:
            curr_best_bid = self.best_bid()
            return curr_best_bid is not None and order.price_in_cents <= curr_best_bid

    def add_order(self, side, quantity, price_in_cents):

        if (
            not isinstance(side, Side)
            or type(quantity) is not int
            or quantity <= 0
            or type(price_in_cents) is not int
            or price_in_cents <= 0
        ):
            raise ValueError("Invalid inputs for Side, Quantity, or Price.")

        order = Order(quantity, price_in_cents, side, seq=self.next_seq)
        self.next_seq += 1
        trades: list[Trade] = []

        while order.quantity and self._crosses(order):
            best_offer_opposite_side_id = (
                self._bids[0][-1] if order.side == Side.Sell else self._asks[0][-1]
            )
            resting: Order = self.orders[best_offer_opposite_side_id]
            fill = min(order.quantity, resting.quantity)
            order.quantity -= fill
            resting.quantity -= fill

            curr_trade = Trade(
                resting.order_id, order.order_id, resting.price_in_cents, fill
            )

            trades.append(curr_trade)

            if resting.quantity == 0:
                self.cancel_order(resting.order_id)
        if order.quantity:
            self.orders[order.order_id] = order

            if order.side == Side.Sell:
                heapq.heappush(self._asks, (price_in_cents, order.seq, order.order_id))

            if order.side == Side.Buy:
                heapq.heappush_max(
                    self._bids, (price_in_cents, -order.seq, order.order_id)
                )

        return AddResult(order.order_id, trades, order.quantity)

    def cancel_order(self, order_id):
        if order_id not in self.orders:
            raise OrderNotFoundError(
                f"Order {order_id} has not been found in the Order Book."
            )
        return self.orders.pop(order_id)

    def best_bid(self):
        while self._bids and self._bids[0][2] not in self.orders:
            heapq.heappop_max(self._bids)
        return self._bids[0][0] if self._bids else None

    def best_ask(self):
        while self._asks and self._asks[0][2] not in self.orders:
            heapq.heappop(self._asks)
        return self._asks[0][0] if self._asks else None

def final_price(amount: int) -> int:
    """Возвращает итоговую стоимость заказа с учетом скидки."""
    if amount <= 0:
        raise ValueError("Сумма заказа должна быть положительной")

    if amount >= 6000:
        return amount * 95 // 100

    return amount

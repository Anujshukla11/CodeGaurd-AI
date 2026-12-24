package com.shop.payment;

/** Validates payment amounts and currency rules prior to charging. */
public class PaymentValidator {
    public boolean isAmountValid(int amountCents) {
        return amountCents > 0 && amountCents <= 10_000_000;
    }

    public boolean isCurrencySupported(String currency) {
        return "USD".equals(currency) || "EUR".equals(currency) || "INR".equals(currency);
    }
}


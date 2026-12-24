package com.shop.payment;

/** Processes validated checkout payments. */
public class PaymentProcessor {
    private final PaymentValidator validator;

    public PaymentProcessor(PaymentValidator validator) {
        this.validator = validator;
    }

    public boolean charge(int amountCents, String currency) {
        if (!this.validator.isAmountValid(amountCents)) {
            return false;
        }
        return this.validator.isCurrencySupported(currency);
    }
}


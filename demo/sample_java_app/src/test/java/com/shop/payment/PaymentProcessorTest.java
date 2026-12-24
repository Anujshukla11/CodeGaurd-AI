package com.shop.payment;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

public class PaymentProcessorTest {
    @Test
    public void validatesAmountAndCurrency() {
        PaymentProcessor processor = new PaymentProcessor(new PaymentValidator());
        assertTrue(processor.charge(1000, "USD"));
        assertFalse(processor.charge(-5, "USD"));
        assertFalse(processor.charge(1000, "XYZ"));
    }
}


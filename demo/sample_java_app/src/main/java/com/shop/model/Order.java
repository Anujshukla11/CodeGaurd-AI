package com.shop.model;

/** Customer checkout order model. */
public class Order {
    private final String orderId;
    private final String userId;
    private final int amountCents;
    private String status;

    public Order(String orderId, String userId, int amountCents) {
        this.orderId = orderId;
        this.userId = userId;
        this.amountCents = amountCents;
        this.status = "PENDING";
    }

    public String getOrderId() {
        return orderId;
    }

    public String getUserId() {
        return userId;
    }

    public int getAmountCents() {
        return amountCents;
    }

    public String getStatus() {
        return status;
    }

    public void markPaid() {
        this.status = "PAID";
    }
}


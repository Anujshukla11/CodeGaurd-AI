package com.shop.order;

import com.shop.auth.AuthController;
import com.shop.model.Order;
import com.shop.payment.PaymentProcessor;

/** Orchestrates authenticated order placement, payment, and confirmation. */
public class OrderService {
    private final AuthController authController;
    private final PaymentProcessor paymentProcessor;
    private final NotificationService notificationService;

    public OrderService(
            AuthController authController,
            PaymentProcessor paymentProcessor,
            NotificationService notificationService) {
        this.authController = authController;
        this.paymentProcessor = paymentProcessor;
        this.notificationService = notificationService;
    }

    public boolean placeOrder(String token, Order order, String currency) {
        if (!this.authController.checkSession(token)) {
            return false;
        }
        String userId = this.authController.currentUser(token);
        if (userId == null || !userId.equals(order.getUserId())) {
            return false;
        }
        boolean paid = this.paymentProcessor.charge(order.getAmountCents(), currency);
        if (!paid) {
            return false;
        }
        order.markPaid();
        this.notificationService.sendReceipt(userId, order.getOrderId());
        return true;
    }
}


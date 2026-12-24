package com.shop.order;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.shop.auth.AuthController;
import com.shop.auth.AuthService;
import com.shop.auth.JwtTokenProvider;
import com.shop.model.Order;
import com.shop.model.UserAccount;
import com.shop.payment.PaymentProcessor;
import com.shop.payment.PaymentValidator;
import org.junit.jupiter.api.Test;

public class OrderServiceTest {
    @Test
    public void placesAuthenticatedOrder() {
        AuthController auth = new AuthController(new AuthService(new JwtTokenProvider()));
        PaymentProcessor payment = new PaymentProcessor(new PaymentValidator());
        NotificationService notify = new NotificationService();
        OrderService orders = new OrderService(auth, payment, notify);

        String token = auth.login(new UserAccount("u9", "buyer@example.com", "USER", true), "pw");
        Order order = new Order("ord-1", "u9", 2500);
        assertTrue(orders.placeOrder(token, order, "USD"));
        assertEquals("PAID", order.getStatus());
        assertTrue(notify.getLastMessage().contains("ord-1"));
    }
}


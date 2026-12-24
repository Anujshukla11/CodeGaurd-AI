package com.shop.order;

/** Sends order confirmation notifications (stubbed for local demo). */
public class NotificationService {
    private String lastMessage = "";

    public void sendReceipt(String userId, String orderId) {
        this.lastMessage = "Receipt for " + orderId + " sent to " + userId;
    }

    public String getLastMessage() {
        return lastMessage;
    }
}


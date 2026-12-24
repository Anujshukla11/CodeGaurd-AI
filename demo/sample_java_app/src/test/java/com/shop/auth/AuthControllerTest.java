package com.shop.auth;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.shop.model.UserAccount;
import org.junit.jupiter.api.Test;

public class AuthControllerTest {
    @Test
    public void handlesLoginSessionAndLogout() {
        AuthController controller = new AuthController(new AuthService(new JwtTokenProvider()));
        UserAccount user = new UserAccount("u7", "user@example.com", "USER", true);
        String token = controller.login(user, "pw");
        assertTrue(controller.checkSession(token));
        assertEquals("u7", controller.currentUser(token));
        controller.logout(token);
        assertFalse(controller.checkSession(token));
    }
}


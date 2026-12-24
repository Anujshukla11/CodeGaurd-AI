# Sample Java App — CodeGuard AI Demo Repository

Self-contained Maven-structured Java project demonstrating authentication, token issuance, payment validation, and order checkout workflows (`10` production classes + `5` JUnit 5 test classes).

## Example Planned Changes to Try in CodeGuard AI

1. **Clear single-target workflow:** `Modify token verification in AuthService`
   - Directly targets `com.shop.auth.AuthService`
   - Finds direct syntax dependents (`AuthController` at hop 1, `OrderService` at hop 2)
   - Recommends `AuthServiceTest`, `AuthControllerTest`, and `OrderServiceTest` (all directly referencing/reaching `AuthService` within `max_hops=2`), while leaving `JwtTokenProviderTest` and `PaymentProcessorTest` unreached
2. **Contract / interface impact:** `Update TokenProvider interface`
   - Traces `JwtTokenProvider` (`implements TokenProvider`) and `AuthService` (`field_type` / `calls`)
3. **Ambiguity clarification:** `Update payment handling`
   - Returns **Clarification Needed** between `PaymentProcessor` and `PaymentValidator` so the developer explicitly picks one target


# RestroPilot: Proposed MVP Core Data Model

This document proposes the MVP data model; it does not describe implemented models or migrations. The MVP serves one restaurant, while restaurant-scoped records retain `restaurant_id` to support additional restaurants later.

## Shared conventions

- Each entity has an `id` primary key. Fields ending in `_id` reference another entity.
- Every entity except Restaurant includes `restaurant_id`, referencing Restaurant.
- Related records must belong to the same restaurant, including references from RecipeItem and OrderItem.
- Use decimal values for money and ingredient quantities, not floating-point values. Monetary amounts use the restaurant's currency.
- Store timestamps consistently in UTC and use the restaurant's timezone for local reporting.
- Preserve records referenced by historical orders; use inactive flags for menu items and ingredients instead of deleting them.

## 1. Restaurant

**Purpose:** Identifies the restaurant and its basic operating context.

**Minimum fields:**
- `id`: restaurant identifier.
- `name`: restaurant name.
- `currency`: currency code used for prices and expenses.
- `timezone`: timezone used for local dates and reporting.
- `created_at`: creation timestamp.

**Relationships:** Has many Users, MenuItems, Ingredients, RecipeItems, Inventory records, Orders, OrderItems, and Expenses. Only one Restaurant is expected in the MVP.

## 2. User

**Purpose:** Represents a person who uses the restaurant's operations system.

**Minimum fields:**
- `id`, `restaurant_id`.
- `name`: display name.
- `email`: contact or account identifier, unique within the restaurant.
- `role`: a simple role such as owner, manager, or staff.
- `is_active`: whether the user is active.
- `created_at`: creation timestamp.

**Relationships:** Belongs to one Restaurant. May record many Orders and Expenses through their optional `recorded_by_user_id` fields. Each User belongs to one restaurant in this proposal.

## 3. MenuItem

**Purpose:** Represents an item the restaurant sells.

**Minimum fields:**
- `id`, `restaurant_id`.
- `name`: menu item name.
- `category`: simple grouping, such as main or beverage.
- `price`: current unit selling price.
- `is_active`: whether the item is currently offered.

**Relationships:** Belongs to one Restaurant. Has many RecipeItems and may appear in many OrderItems.

## 4. Ingredient

**Purpose:** Identifies an ingredient used in recipes and tracked in inventory.

**Minimum fields:**
- `id`, `restaurant_id`.
- `name`: ingredient name.
- `unit`: canonical stock and recipe unit, such as grams, milliliters, or pieces.
- `unit_cost`: current decimal cost per canonical ingredient unit, used for food-cost and menu-profitability calculations.
- `is_active`: whether the ingredient is actively used.

**Relationships:** Belongs to one Restaurant. Appears in many RecipeItems and has one Inventory record for its current stock balance.

**Cost note:** This is the current MVP cost value; detailed supplier/purchase price history is outside the current scope.

## 5. RecipeItem

**Purpose:** Connects a MenuItem to an Ingredient and defines the ingredient quantity required to make one unit of that menu item.

**Minimum fields:**
- `id`, `restaurant_id`.
- `menu_item_id`: the MenuItem being prepared.
- `ingredient_id`: the Ingredient required.
- `quantity_required`: positive decimal quantity per menu item unit, expressed in the Ingredient's canonical unit.

**Relationships:** Belongs to one Restaurant, one MenuItem, and one Ingredient. Together, RecipeItems define the many-to-many relationship between menu items and ingredients. Keep each menu-item/ingredient pair unique within its restaurant.

## 6. Inventory

**Purpose:** Tracks the current quantity of an Ingredient available at the restaurant.

**Minimum fields:**
- `id`, `restaurant_id`.
- `ingredient_id`: the Ingredient being tracked.
- `quantity_on_hand`: current decimal stock quantity in the Ingredient's canonical unit; initially zero.
- `updated_at`: timestamp of the latest balance update.

**Relationships:** Belongs to one Restaurant and one Ingredient. Enforce one Inventory record per `(restaurant_id, ingredient_id)`. This is a current balance, not a stock movement history.

## 7. Order

**Purpose:** Groups the items sold in a single restaurant order.

**Minimum fields:**
- `id`, `restaurant_id`.
- `status`: a simple state such as open, completed, or cancelled.
- `created_at`: time the order was recorded.
- `completed_at`: completion timestamp, nullable until completed.
- `recorded_by_user_id`: optional User who recorded the order.

**Relationships:** Belongs to one Restaurant and contains one or more OrderItems. May reference one User. Create the order and its initial items together so a saved order is not empty. Calculate its item subtotal from its OrderItems.

## 8. OrderItem

**Purpose:** Records one menu item line within an order.

**Minimum fields:**
- `id`, `restaurant_id`.
- `order_id`: owning Order.
- `menu_item_id`: MenuItem sold.
- `quantity`: positive integer number of units sold.
- `sale_price`: unit sale price captured when ordered, rather than the line total.

**Relationships:** Belongs to one Restaurant, one Order, and one MenuItem. The line total is `quantity * sale_price`. Preserve the captured sale price when the MenuItem's current price changes.

## 9. Expense

**Purpose:** Records restaurant operating expenses, such as rent, utilities, or maintenance.

**Minimum fields:**
- `id`, `restaurant_id`.
- `category`: simple expense category.
- `amount`: positive decimal expense amount in the restaurant's currency.
- `incurred_on`: date the expense occurred.
- `description`: short explanation.
- `recorded_by_user_id`: optional User who recorded the expense.
- `created_at`: record creation timestamp.

**Relationships:** Belongs to one Restaurant and may reference one User. An Expense does not automatically change Inventory.

## Scope boundary

This proposal contains only the nine entities above. Forecasting, AI/agent data, payroll, reservations, customers, suppliers, and purchasing are outside the current scope. It introduces no SQLAlchemy models, migrations, or database tables.

from flask import Flask, render_template, request, redirect, session
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "smartbite_secret_key"

# ---------------- DATABASE ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "smartbite.db")


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------- HOME ----------------
@app.route("/")
def index():
    conn = get_db_connection()
    restaurants = conn.execute("SELECT * FROM Restaurants").fetchall()
    conn.close()
    return render_template("index.html", restaurants=restaurants)


# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        location = request.form["location"]

        conn = get_db_connection()
        conn.execute(
            "INSERT INTO Users (name, email, password, location) VALUES (?, ?, ?, ?)",
            (name, email, password, location),
        )
        conn.commit()
        conn.close()

        return redirect("/login")

    return render_template("register.html")


# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()

        user = conn.execute(
            "SELECT * FROM Users WHERE email=? AND password=?",
            (email, password)
        ).fetchone()

        conn.close()

        if user:

            session.clear()   # clear old session safely

            session["user_id"] = user["user_id"]
            session["user_name"] = user["name"]

            # Safe role handling
            if "role" in user.keys():
                session["role"] = user["role"]
            else:
                session["role"] = "user"

            return redirect("/")

        else:
            return "Invalid Email or Password"

    return render_template("login.html")

# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ---------------- RESTAURANT DETAIL ----------------
@app.route("/restaurant/<int:restaurant_id>")
def restaurant_detail(restaurant_id):
    conn = get_db_connection()

    restaurant = conn.execute(
        "SELECT * FROM Restaurants WHERE restaurant_id = ?",
        (restaurant_id,)
    ).fetchone()

    menu_items = conn.execute(
        "SELECT * FROM Menu_Items WHERE restaurant_id = ?",
        (restaurant_id,)
    ).fetchall()

    conn.close()

    return render_template("restaurant.html",
                           restaurant=restaurant,
                           menu_items=menu_items)


# ---------------- ADD TO CART ----------------
@app.route("/add_to_cart/<int:menu_id>")
def add_to_cart(menu_id):
    if "cart" not in session:
        session["cart"] = {}

    cart = session["cart"]

    if str(menu_id) in cart:
        cart[str(menu_id)] += 1
    else:
        cart[str(menu_id)] = 1

    session["cart"] = cart
    return redirect(request.referrer)

@app.route("/health_recommendations", methods=["GET", "POST"])
def health_recommendations():

    items = []
    message = None

    if request.method == "POST":

        goal = request.form.get("goal")
        diet = request.form.get("diet")

        conn = get_db_connection()

        base_query = "SELECT * FROM Menu_Items WHERE 1=1"
        params = []

        # Diet Filter
        if diet == "Veg":
            base_query += " AND is_veg = 1"

        # Goal Logic
        if goal == "Weight Loss":
            base_query += " AND calories <= 500 ORDER BY calories ASC"
            message = "Low calorie meals recommended for weight loss."

        elif goal == "Weight Gain":
            base_query += " ORDER BY calories DESC"
            message = "High calorie meals recommended for weight gain."

        elif goal == "Maintain":
            base_query += " AND calories BETWEEN 400 AND 700"
            message = "Balanced meals for maintaining weight."

        else:
            base_query += " ORDER BY RANDOM()"

        base_query += " LIMIT 6"

        items = conn.execute(base_query, params).fetchall()
        conn.close()

    return render_template("health.html", items=items, message=message)
# ---------------- VIEW CART ----------------
@app.route("/cart")
def view_cart():
    if "cart" not in session or not session["cart"]:
        return render_template("cart.html", items=[], total=0)

    cart = session["cart"]
    conn = get_db_connection()

    items = []
    total = 0

    for menu_id, quantity in cart.items():
        item = conn.execute(
            "SELECT * FROM Menu_Items WHERE menu_id = ?",
            (menu_id,)
        ).fetchone()

        item_total = item["price"] * quantity
        total += item_total

        items.append({
            "name": item["item_name"],
            "price": item["price"],
            "quantity": quantity,
            "item_total": item_total
        })

    conn.close()

    return render_template("cart.html", items=items, total=total)


# ---------------- PLACE ORDER ----------------
@app.route("/place_order")
def place_order():
    if "user_id" not in session:
        return redirect("/login")

    if "cart" not in session or not session["cart"]:
        return redirect("/cart")

    user_id = session["user_id"]
    cart = session["cart"]

    conn = get_db_connection()

    total = 0
    for menu_id, quantity in cart.items():
        item = conn.execute(
            "SELECT price FROM Menu_Items WHERE menu_id = ?",
            (menu_id,)
        ).fetchone()
        total += item["price"] * quantity

    cursor = conn.execute(
        "INSERT INTO Orders (user_id, total_amount) VALUES (?, ?)",
        (user_id, total)
    )

    order_id = cursor.lastrowid

    for menu_id, quantity in cart.items():
        conn.execute(
            "INSERT INTO Order_Items (order_id, menu_id, quantity) VALUES (?, ?, ?)",
            (order_id, menu_id, quantity)
        )

    conn.commit()
    conn.close()

    session["cart"] = {}

    return redirect("/orders")


# ---------------- ORDER HISTORY ----------------
@app.route("/orders")
def order_history():
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    conn = get_db_connection()
    orders = conn.execute(
        "SELECT * FROM Orders WHERE user_id = ? ORDER BY order_date DESC",
        (user_id,)
    ).fetchall()
    conn.close()

    return render_template("orders.html", orders=orders)

def admin_required():
    if "role" not in session:
        return False
    if session["role"] != "admin":
        return False
    return True
@app.route("/admin_dashboard")
def admin_dashboard():

    # 🔐 Proper Protection
    if "user_id" not in session:
        return redirect("/login")

    if not admin_required():
        return "Unauthorized Access", 403

    conn = get_db_connection()

    # 📊 Analytics Queries
    total_users = conn.execute(
        "SELECT COUNT(*) FROM Users"
    ).fetchone()[0]

    total_orders = conn.execute(
        "SELECT COUNT(*) FROM Orders"
    ).fetchone()[0]

    total_revenue = conn.execute(
        "SELECT IFNULL(SUM(total_amount),0) FROM Orders"
    ).fetchone()[0]

    avg_order_value = conn.execute(
        "SELECT IFNULL(AVG(total_amount),0) FROM Orders"
    ).fetchone()[0]

    most_ordered_item = conn.execute("""
        SELECT m.item_name, COUNT(*) as total
        FROM Order_Items oi
        JOIN Menu_Items m ON oi.menu_id = m.menu_id
        GROUP BY oi.menu_id
        ORDER BY total DESC
        LIMIT 1
    """).fetchone()

    top_restaurant = conn.execute("""
        SELECT r.name, COUNT(*) as total_orders
        FROM Orders o
        JOIN Order_Items oi ON o.order_id = oi.order_id
        JOIN Menu_Items m ON oi.menu_id = m.menu_id
        JOIN Restaurants r ON m.restaurant_id = r.restaurant_id
        GROUP BY r.restaurant_id
        ORDER BY total_orders DESC
        LIMIT 1
    """).fetchone()

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total_users=total_users,
        total_orders=total_orders,
        total_revenue=total_revenue,
        avg_order_value=avg_order_value,
        most_ordered_item=most_ordered_item,
        top_restaurant=top_restaurant
    )
# ---------------- AI PICKS (HYBRID RECOMMENDATION) ----------------
@app.route("/recommendations")
def recommendations():

    if "user_id" not in session:
        return redirect("/login")

    import pandas as pd
    from sklearn.metrics.pairwise import cosine_similarity

    user_id = int(session["user_id"])

    conn = get_db_connection()

    data = conn.execute("""
        SELECT o.user_id, oi.menu_id, m.category
        FROM Orders o
        JOIN Order_Items oi ON o.order_id = oi.order_id
        JOIN Menu_Items m ON oi.menu_id = m.menu_id
    """).fetchall()

    if not data:
        items = conn.execute("""
            SELECT * FROM Menu_Items
            ORDER BY RANDOM()
            LIMIT 6
        """).fetchall()
        conn.close()
        return render_template("recommendations.html", items=items)

    df = pd.DataFrame(data, columns=["user_id", "menu_id", "category"])

    # Make sure user_id is int
    df["user_id"] = df["user_id"].astype(int)

    recommended_ids = set()

    # ---------------- Collaborative Filtering ----------------
    user_item_matrix = pd.crosstab(df["user_id"], df["menu_id"])

    if user_id in user_item_matrix.index and len(user_item_matrix.index) > 1:

        similarity = cosine_similarity(user_item_matrix)
        similarity_df = pd.DataFrame(
            similarity,
            index=user_item_matrix.index,
            columns=user_item_matrix.index
        )

        similar_users = similarity_df[user_id].sort_values(ascending=False)

        user_items = df[df["user_id"] == user_id]["menu_id"].values

        for other_user in similar_users.index[1:]:
            other_items = df[df["user_id"] == other_user]["menu_id"].values

            for item in other_items:
                if item not in user_items:
                    recommended_ids.add(item)

            if len(recommended_ids) >= 6:
                break

    # ---------------- Category Based Boost ----------------
    user_categories = df[df["user_id"] == user_id]["category"].unique()

    if len(user_categories) > 0:
        placeholders = ",".join(["?"] * len(user_categories))
        category_items = conn.execute(
            f"SELECT menu_id FROM Menu_Items WHERE category IN ({placeholders})",
            tuple(user_categories)
        ).fetchall()

        for row in category_items:
            recommended_ids.add(row["menu_id"])

    # ---------------- Final Fetch ----------------
    items = []

    if recommended_ids:
        placeholders = ",".join(["?"] * len(recommended_ids))
        items = conn.execute(
            f"SELECT * FROM Menu_Items WHERE menu_id IN ({placeholders}) LIMIT 6",
            tuple(recommended_ids)
        ).fetchall()

    # Final fallback
    if not items:
        items = conn.execute("""
            SELECT * FROM Menu_Items
            ORDER BY RANDOM()
            LIMIT 6
        """).fetchall()

    conn.close()

    return render_template("recommendations.html", items=items)
# ---------------- ADVANCED HEALTH AI ----------------
@app.route("/bmi_recommendation", methods=["GET", "POST"])
def bmi_recommendation():

    bmi = None
    category = None
    items = []

    if request.method == "POST":
        try:
            height = float(request.form["height"])
            weight = float(request.form["weight"])

            if height > 0 and weight > 0:

                bmi = weight / (height * height)

                conn = get_db_connection()

                # ---------------- BMI Category Logic ----------------
                if bmi < 18.5:
                    category = "Underweight"
                    query = "SELECT * FROM Menu_Items ORDER BY calories DESC LIMIT 6"

                elif 18.5 <= bmi < 25:
                    category = "Normal"
                    query = "SELECT * FROM Menu_Items WHERE calories BETWEEN 400 AND 700 LIMIT 6"

                elif 25 <= bmi < 30:
                    category = "Overweight"
                    query = "SELECT * FROM Menu_Items WHERE calories <= 500 ORDER BY calories ASC LIMIT 6"

                else:
                    category = "Obese"
                    query = "SELECT * FROM Menu_Items WHERE calories <= 400 ORDER BY calories ASC LIMIT 6"

                items = conn.execute(query).fetchall()
                conn.close()

        except:
            bmi = None
  
    return render_template("bmi.html", bmi=bmi, category=category, items=items)
    conn = get_db_connection()

    # Total Users
    total_users = conn.execute(
        "SELECT COUNT(*) FROM Users"
    ).fetchone()[0]

    # Total Orders
    total_orders = conn.execute(
        "SELECT COUNT(*) FROM Orders"
    ).fetchone()[0]

    # Total Revenue
    total_revenue = conn.execute(
        "SELECT IFNULL(SUM(total_amount),0) FROM Orders"
    ).fetchone()[0]

    # Average Order Value
    avg_order_value = conn.execute(
        "SELECT IFNULL(AVG(total_amount),0) FROM Orders"
    ).fetchone()[0]

    # Most Ordered Item
    most_ordered_item = conn.execute("""
        SELECT m.item_name, COUNT(*) as total
        FROM Order_Items oi
        JOIN Menu_Items m ON oi.menu_id = m.menu_id
        GROUP BY oi.menu_id
        ORDER BY total DESC
        LIMIT 1
    """).fetchone()

    # Top Restaurant
    top_restaurant = conn.execute("""
        SELECT r.name, COUNT(*) as total_orders
        FROM Orders o
        JOIN Order_Items oi ON o.order_id = oi.order_id
        JOIN Menu_Items m ON oi.menu_id = m.menu_id
        JOIN Restaurants r ON m.restaurant_id = r.restaurant_id
        GROUP BY r.restaurant_id
        ORDER BY total_orders DESC
        LIMIT 1
    """).fetchone()

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total_users=total_users,
        total_orders=total_orders,
        total_revenue=total_revenue,
        avg_order_value=avg_order_value,
        most_ordered_item=most_ordered_item,
        top_restaurant=top_restaurant
    )
# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)
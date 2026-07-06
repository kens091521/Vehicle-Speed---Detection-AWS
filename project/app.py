from flask import Flask, render_template, jsonify

app = Flask(__name__)

# =========================
# Routes
# =========================
@app.route("/")
def index():
    return render_template("index.html")

# =========================
# Run
# =========================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)
import os
from flask import Flask, render_template, jsonify
from dotenv import load_dotenv

# Construct explicit path to .env file in src/ based on the location of app.py
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
load_dotenv(dotenv_path=env_path)


def create_app():
    """
    Application factory function for KGiSL Institute of Technology Admission Chatbot.
    Initializes and configures the Flask application instance.
    """
    # Resolve absolute paths for template and static directories
    templates_dir = os.path.join(base_dir, "templates")
    static_dir = os.path.join(base_dir, "static")

    # Initialize Flask app with explicit template and static folder locations
    app = Flask(
        __name__,
        template_folder=templates_dir,
        static_folder=static_dir
    )

    # Configure SECRET_KEY from environment with a safe fallback strictly for local development.
    # Note: A strong secret key must be configured in production via the SECRET_KEY environment variable.
    app.config["SECRET_KEY"] = os.getenv(
        "SECRET_KEY", "kgisl-admission-chatbot-dev-fallback-secret-key"
    )

    # --------------------------------------------------------------------------
    # Routes
    # --------------------------------------------------------------------------

    @app.route("/")
    def home():
        """
        Home route that renders the initial landing / chatbot interface (index.html).
        """
        return render_template("index.html")

    @app.route("/health")
    def health():
        """
        Health-check route to verify that the application server is up and running.
        Returns JSON: {"status": "healthy"}
        """
        return jsonify({"status": "healthy"})

    return app


# Allows running this file directly for development testing
if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="127.0.0.1", port=5000)

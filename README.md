# Money Tracker

A simple, local-first web application for tracking personal income and expenses.

## Features
* **Transaction Management:** Add income and expense transactions.
* **Categorization:** Easily categorize expenses to see where your money goes.
* **Visual Breakdown:** View a quick summary of spending by category.
* **Account Summary:** Track total income, expenses, and current balance.
* **Authentication:** Support for user accounts to keep data private.

## Getting Started
1. Download all files.
2. Ensure you have Python 3 installed.
3. Run the application by executing the provided command file for your system (e.g., `Money Tracker.command` on macOS/Linux).
4. The app will start a local server, typically available at `http://127.0.0.1:8000/`.

## How it Works
* **Local Data:** The application uses a local SQLite database (`money_tracker.db`) to store your transactions and user data.
* **Authentication:** Users can sign up or log in to manage their own financial records.
* **Technology:** Built with Python's built-in `http.server` and `sqlite3` libraries, making it lightweight and easy to run without complex dependencies.

## Project Structure
* **app.py:** The core application, handling routing, database connectivity, and session management.
* **templates/index.html:** The main dashboard view, incorporating transactional data and UI controls.
* **templates/layout.html:** The global CSS styles and HTML skeleton ensuring a consistent look and feel.
* **Money Tracker.command:** A shell script that automates the Python environment setup and server launch.
* **Open Money Tracker.html:** A quick-access landing page that automatically redirects users to the running server.
* **money_tracker.db:** A local SQLite file generated at runtime to store persistent user and transaction records.

## How to Customize
* **Categories:** Modify the `CATEGORIES` list in `app.py` to tailor the tracker to your specific spending habits.
* **Styling:** Update the CSS variables within the `<style>` block in `layout.html` to change the application's color scheme or spacing.
* **Authentication:** The current setup uses a lightweight, local-session approach; you can expand `app.py` to integrate external OAuth providers or strengthen password validation as needed.

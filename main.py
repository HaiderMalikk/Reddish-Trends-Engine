"""
This module sets up a Flask web server that provides endpoints for stock market sentiment analysis.
It integrates with various analysis functions to perform general and specific stock analyses,
caches the results, and provides analysis functions for scheduled updates.
Key functionalities include:
- Performing general stock market sentiment analysis based on subreddit data.
- Performing specific stock analysis based on user-defined parameters.
- Caching analysis results to improve performance and reduce redundant computations.
- Providing endpoints for retrieving cached analysis or triggering fresh analyses.
- Handling customizable analysis requests via a playground endpoint.
Modules and libraries used:
- Flask: For creating the web server and handling HTTP requests.
- Flask-CORS: For enabling Cross-Origin Resource Sharing.
- Various custom modules (market_sentiment_analysis, data_processing, gpt_processing) for performing the actual analysis.
Endpoints:
- /api/home: Handles GET and POST requests for general analysis of stock data.
- /api/playground: Handles POST requests for customizable stock analysis based on user-defined parameters.
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from market_sentiment_analysis import run_general_analysis, run_specific_stock_analysis
from data_processing import get_top_stock, get_worst_stock, get_rising_stock
from gpt_processing import analyze_stock_data_with_gpt
from analysis_validation import validate_analysis_data
import json
import os
from datetime import datetime
import httpx

app = Flask(__name__)
CORS(app, origins=["https://www.reddishtrends.com"], supports_credentials=True) # support credentials for cookies 
print("Flask server started")

ALLOWED_ORIGINS = {"https://www.reddishtrends.com"}

@app.before_request
def check_origin():
    """Manually enforce allowed origins and block localhost."""
    # Get request's 'Origin' header
    origin = request.headers.get("Origin")
    if origin and origin not in ALLOWED_ORIGINS:
        return jsonify({"error": "Unauthorized origin"}), 403
    # Block Postman, curl, and non-browser requests (empty referer)
    referer = request.headers.get("Referer")
    if referer and "reddishtrends.com" not in referer:
        return jsonify({"error": "Forbidden"}), 403

BLOB_KEY = "cached_analysis.json"
LAST_GOOD_BLOB_KEY = "last_good_analysis.json"


def _read_analysis(bucket, key):
    """Return the raw Blob analysis, or None when the object cannot be read."""
    from upstash_blob import BlobError

    try:
        return bucket.get(key).json()
    except (BlobError, httpx.HTTPError, OSError, ValueError) as error:
        print(f"Unable to read Blob object {key} ({type(error).__name__})")
        return None


def _validate_blob_analysis(analysis, key, allow_missing_market_data=False):
    if analysis is None:
        return None
    try:
        validated_analysis = validate_analysis_data(
            analysis, allow_missing_market_data=allow_missing_market_data
        )
        validation_status = (
            "structurally valid degraded candidate"
            if allow_missing_market_data
            else "validated analysis"
        )
        print(
            f"Loaded {validation_status} from {key} "
            f"(last_updated={validated_analysis['last_updated']})"
        )
        return validated_analysis
    except ValueError as error:
        print(f"Invalid analysis in Blob object {key}: {error}")
        return None


def load_cached_analysis():
    """Load a valid analysis, or a clearly marked degraded cache as a last resort."""
    if os.environ.get("UPSTASH_BLOB_TOKEN"):
        from upstash_blob import BlobError, Bucket

        try:
            with Bucket.from_env() as bucket:
                raw_analysis = _read_analysis(bucket, BLOB_KEY)
                analysis = _validate_blob_analysis(raw_analysis, BLOB_KEY)
                if analysis is not None:
                    return analysis
                print("Trying last-known-good analysis in Blob")
                last_good = _read_analysis(bucket, LAST_GOOD_BLOB_KEY)
                analysis = _validate_blob_analysis(last_good, LAST_GOOD_BLOB_KEY)
                if analysis is not None:
                    return analysis

                degraded_analysis = _validate_blob_analysis(
                    raw_analysis, BLOB_KEY, allow_missing_market_data=True
                )
                if degraded_analysis is not None:
                    print(
                        "No valid last-good analysis exists; serving cached analysis "
                        "as degraded fallback"
                    )
                    degraded_analysis = dict(degraded_analysis)
                    degraded_analysis["analysis_status"] = "degraded_fallback"
                    return degraded_analysis
                return None
        except (BlobError, httpx.HTTPError, OSError, ValueError) as error:
            print(f"Unable to access Blob ({type(error).__name__})")
    else:
        print("UPSTASH_BLOB_TOKEN is required to load analysis")
    return None


def save_cached_analysis(analysis_data):
    """Save a validated analysis and its last-known-good copy to shared Blob storage."""
    validate_analysis_data(analysis_data)
    if os.environ.get("UPSTASH_BLOB_TOKEN"):
        from upstash_blob import Bucket

        with Bucket.from_env() as bucket:
            bucket.put(
                LAST_GOOD_BLOB_KEY,
                json.dumps(analysis_data),
                content_type="application/json",
                cache="no-store",
            )
            bucket.put(
                BLOB_KEY,
                json.dumps(analysis_data),
                content_type="application/json",
                cache="no-store",
            )
    else:
        raise RuntimeError("UPSTASH_BLOB_TOKEN is required to save analysis")
    print(f"Saved validated analysis to Blob objects {BLOB_KEY} and {LAST_GOOD_BLOB_KEY}")


def _create_general_analysis():
    """Build the general analysis without writing it to the shared cache."""
    subreddits = ["wallstreetbets", "stocks", "stockmarket"]

    # Run the general analysis
    general_analysis = run_general_analysis(subreddits, 100)

    # get the top stock, worst stock and rising stock
    top_stock = get_top_stock(general_analysis)
    worst_stock = get_worst_stock(general_analysis)
    # Add a safety check for rising stocks
    rising_stocks = get_rising_stock(general_analysis)
    # Initialize rising_stock to None by default
    rising_stock = None
    if rising_stocks:
        if len(rising_stocks) > 1:
            rising_stock = rising_stocks[1]  # Get second rising stock to avoid overlap
        elif len(rising_stocks) > 0:
            rising_stock = rising_stocks[0]  # Only one rising stock available

    # Analyze the top, worst and rising stocks with GPT if available
    top_gpt_analysis = analyze_stock_data_with_gpt(top_stock) if top_stock else None
    worst_gpt_analysis = (
        analyze_stock_data_with_gpt(worst_stock) if worst_stock else None
    )
    rising_gpt_analysis = (
        analyze_stock_data_with_gpt(rising_stock) if rising_stock else None
    )

    # Prepare the response data
    response = {}

    # Handle top stock data
    if not top_stock:
        response["Top_Stock"] = "None"
    else:
        if top_gpt_analysis is None:
            raise ValueError("Top_Stock GPT analysis is missing")
        response["Top_Stock"] = {
            "symbol": top_stock["symbol"],
            "company_name": top_stock["company_name"],
            "count": top_stock["count"],
            "sentiment": top_stock["sentiment"],
            "post": top_stock["post"],
            "price": top_stock["price"],
            "high": top_stock["high"],
            "low": top_stock["low"],
            "change": top_stock["change"],
            "percentage_change": top_stock["percentage_change"],
            "rsi": top_stock["rsi"],
            "GPT_Analysis": {
                "overview": top_gpt_analysis["overview"],
                "market_sentiment": top_gpt_analysis["market_sentiment"],
                "technical_analysis": top_gpt_analysis["technical_analysis"],
                "fundamental_analysis": top_gpt_analysis["fundamental_analysis"],
                "prediction": top_gpt_analysis["prediction"],
                "Confidence Score": top_gpt_analysis["Confidence Score"],
            },
        }

    # Handle worst stock data
    if not worst_stock:
        response["Worst_Stock"] = "None"
    else:
        if worst_gpt_analysis is None:
            raise ValueError("Worst_Stock GPT analysis is missing")
        response["Worst_Stock"] = {
            "symbol": worst_stock["symbol"],
            "company_name": worst_stock["company_name"],
            "count": worst_stock["count"],
            "sentiment": worst_stock["sentiment"],
            "post": worst_stock["post"],
            "price": worst_stock["price"],
            "high": worst_stock["high"],
            "low": worst_stock["low"],
            "change": worst_stock["change"],
            "percentage_change": worst_stock["percentage_change"],
            "rsi": worst_stock["rsi"],
            "GPT_Analysis": {
                "overview": worst_gpt_analysis["overview"],
                "market_sentiment": worst_gpt_analysis["market_sentiment"],
                "technical_analysis": worst_gpt_analysis["technical_analysis"],
                "fundamental_analysis": worst_gpt_analysis["fundamental_analysis"],
                "prediction": worst_gpt_analysis["prediction"],
                "Confidence Score": worst_gpt_analysis["Confidence Score"],
            },
        }

    # Handle rising stock data
    if not rising_stock:
        response["Rising_Stock"] = "None"
    else:
        if rising_gpt_analysis is None:
            raise ValueError("Rising_Stock GPT analysis is missing")
        response["Rising_Stock"] = {
            "symbol": rising_stock["symbol"],
            "company_name": rising_stock["company_name"],
            "count": rising_stock["count"],
            "sentiment": rising_stock["sentiment"],
            "post": rising_stock["post"],
            "price": rising_stock["price"],
            "high": rising_stock["high"],
            "low": rising_stock["low"],
            "change": rising_stock["change"],
            "percentage_change": rising_stock["percentage_change"],
            "rsi": rising_stock["rsi"],
            "GPT_Analysis": {
                "overview": rising_gpt_analysis["overview"],
                "market_sentiment": rising_gpt_analysis["market_sentiment"],
                "technical_analysis": rising_gpt_analysis["technical_analysis"],
                "fundamental_analysis": rising_gpt_analysis["fundamental_analysis"],
                "prediction": rising_gpt_analysis["prediction"],
                "Confidence Score": rising_gpt_analysis["Confidence Score"],
            },
        }

    # Add timestamp to the response
    return {
        "response": response,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def perform_general_analysis():
    """Perform general analysis, preserving the previous result if the new one is invalid."""
    print(f"Starting scheduled general analysis at {datetime.now()}")
    try:
        response_data = _create_general_analysis()
        validate_analysis_data(response_data)
    except (KeyError, TypeError, ValueError, IndexError) as error:
        print(f"Fresh analysis was invalid ({type(error).__name__}): {error}")
        previous_analysis = load_cached_analysis()
        if previous_analysis is not None:
            if previous_analysis.get("analysis_status") == "degraded_fallback":
                print("Returning degraded cached analysis; invalid result was not cached")
            else:
                print("Returning the last valid analysis; invalid result was not cached")
            return previous_analysis
        raise

    save_cached_analysis(response_data)
    print("General analysis completed and cached")
    return response_data


def perform_playground_general_analysis(parameters):
    """
    Perform a customizable general analysis based on provided parameters
    No caching is done for playground results
    """
    subreddits = parameters.get(
        "subreddits", ["wallstreetbets", "stocks", "stockmarket"]
    )
    limit = int(parameters.get("limit", 10))
    comment_limit = int(parameters.get("comment_limit", 10))
    sort = parameters.get("sort", "hot")
    time = parameters.get("time", None)
    period = parameters.get("period", "1mo")

    # signal from frontend to set time to None further checks done in sentiment_analysis.py but this is a workaround
    if time == "none":
        time = None

    print(
        f"Running playground general analysis with: subreddits={subreddits}, limit={limit}, comment_limit={comment_limit}, sort={sort}, time={time}, period={period}"
    )

    # Run the general analysis with custom parameters
    general_analysis = run_general_analysis(
        subreddits, limit, comment_limit, sort, time, period
    )

    # Process the results
    response_data = {
        "analysis_results": general_analysis,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    return response_data


def perform_playground_specific_analysis(parameters):
    """
    Perform a customizable specific stock analysis based on provided parameters
    No caching is done for playground results
    """
    subreddits = parameters.get(
        "subreddits", ["wallstreetbets", "stocks", "stockmarket"]
    )
    stocks = parameters.get("stocks", ["$AAPL", "$TSLA"])
    limit = int(parameters.get("limit", 10))
    comment_limit = int(parameters.get("comment_limit", 10))
    sort = parameters.get("sort", "hot")
    time = parameters.get("time", None)
    period = parameters.get("period", "1mo")

    # signal from frontend to set time to None further checks done in sentiment_analysis.py but this is a workaround
    if time == "none":
        time = None

    print(
        f"Running playground specific analysis with: subreddits={subreddits}, stocks={stocks}, limit={limit}, comment_limit={comment_limit}, sort={sort}, time={time}, period={period}"
    )

    # Run the specific stock analysis with custom parameters
    specific_analysis = run_specific_stock_analysis(
        subreddits, stocks, limit, comment_limit, sort, time, period
    )

    # Process the results
    response_data = {
        "analysis_results": specific_analysis,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    return response_data


@app.route("/api/playground", methods=["POST"])
def playground_analysis():
    """
    Endpoint for playground analysis requests.
    Supported request types:
    - getplaygroundgeneralanalysis: Perform a general sentiment analysis with custom parameters
    - getplaygroundspecificanalysis: Perform a specific stock sentiment analysis with custom parameters
    Returns analysis results as a JSON object
    """
    if request.method == "POST":
        try:
            data = request.get_json()
            print("Playground data received:", data)

            if not data or "request" not in data or "type" not in data["request"]:
                return jsonify({"error": "Invalid request format"}), 400

            request_type = data["request"]["type"]
            parameters = data["request"].get("parameters", {})

            if request_type == "getplaygroundgeneralanalysis":
                print("Processing playground general analysis request")
                result = perform_playground_general_analysis(parameters)
                return jsonify(result)

            elif request_type == "getplaygroundspecificanalysis":
                print("Processing playground specific stock analysis request")
                result = perform_playground_specific_analysis(parameters)
                return jsonify(result)

            else:
                return jsonify({"error": f"Unknown request type: {request_type}"}), 400

        except Exception as e:
            print(f"Error processing playground request: {str(e)}")
            return jsonify({"error": f"Error processing request: {str(e)}"}), 500

    return jsonify({"error": "Method not allowed"}), 405


@app.route("/api/home", methods=["GET", "POST"])
def get_analysis():
    """
    Endpoint to handle GET and POST requests for general analysis of stock data.

    POST requests:
    - "getgeneralanalysis": Returns the shared analysis from Blob.
    - "redogeneralanalysis": Performs a fresh analysis and updates the cache for all users.

    GET requests:
    - Returns a default response with a message indicating that this endpoint supports POST requests for processing data.
    """
    if request.method == "POST":
        data = request.get_json()
        print("data received=", data)

        request_type = data["request"]["type"]

        if request_type == "getgeneralanalysis":
            analysis = load_cached_analysis()
            if analysis:
                return jsonify(analysis)
            return jsonify({"error": "Analysis is not available yet"}), 503

        elif request_type == "redogeneralanalysis":
            # Perform fresh analysis and update the cache for all users
            print("Performing fresh analysis as requested by user")
            analysis_result = perform_general_analysis()
            print("Analysis redone and cache updated for all users")
            return jsonify(analysis_result)

    elif request.method == "GET":
        print("GET request received. Returning default response.")
        return jsonify(
            {
                "message": "This endpoint supports POST requests for processing data.",
            }
        )


# this is the main function that runs the app
if __name__ == "__main__":
    app.run(port=5000)
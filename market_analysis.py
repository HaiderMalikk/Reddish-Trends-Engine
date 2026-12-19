"""
This module provides functions for analyzing stock market data using yfinance and calculating various metrics such as
percentage change and Relative Strength Index (RSI). It includes functions to perform daily, short period, monthly,
and long period analyses of stock data. Additionally, it fetches stock data for a given symbol and period, and merges
Reddit sentiment analysis with the stock data.
Functions:
- calculate_percentage_change(current_price, previous_price): Calculates the percentage change between two prices.
- calculate_rsi(data, periods=14): Calculates the Relative Strength Index (RSI) based on closing prices.
- daily_analysis(data, company_name): Analyzes stock data for a daily period.
- short_period_analysis(data, company_name): Analyzes stock data for short periods (5 days).
- monthly_analysis(data, company_name): Analyzes stock data for a monthly period.
- long_period_analysis(data, company_name): Analyzes stock data for long periods (3 months, 6 months, 1 year, etc.).
- get_stock_data(symbol, stock_period): Fetches stock data for a given symbol and period using yfinance and calculates the RSI value.
- merge_stock_data(reddit_analysis, stock_period): Merges Reddit sentiment analysis with stock data using yfinance.
"""

import threading
import time

import yfinance as yf


_STOCK_DATA_CACHE_TTL_SECONDS = 300
_MIN_YFINANCE_REQUEST_INTERVAL_SECONDS = 0.5
_stock_data_cache = {}
_stock_data_lock = threading.Lock()
_last_yfinance_request_at = 0.0


def _is_rate_limit_error(error):
    error_text = f"{type(error).__name__} {error}".lower()
    return "rate limit" in error_text or "too many requests" in error_text


def calculate_percentage_change(current_price, previous_price):
    """
    Calculate percentage change between two prices.

    Parameters:
        current_price (float): Current price
        previous_price (float): Previous price

    Returns:
        float: Percentage change
    """
    return ((current_price - previous_price) / previous_price) * 100


def calculate_rsi(data, periods=14):
    """
    Calculate RSI based on closing prices.

    Parameters:
        data (DataFrame): Stock price data
        periods (int): Number of periods for RSI calculation

    Returns:
        float: The RSI value or 0 if not enough data
    """
    if len(data) < periods + 1:
        return 0

    delta = data["Close"].diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    avg_up = up.rolling(periods).mean()
    avg_down = down.rolling(periods).mean()
    rs = avg_up / avg_down
    rsi = 100 - (100 / (1 + rs))

    return 0 if rsi.empty else float(rsi.iloc[-1])


def daily_analysis(data, company_name):
    """
    Analyze stock data for daily period.

    Parameters:
        data (DataFrame): Stock price data
        company_name (str): Company name

    Returns:
        dict: Stock analysis data for daily period
    """
    current_close = float(data["Close"].iloc[-1])

    # For daily, we compare close with open
    percentage_change = calculate_percentage_change(
        current_close, float(data["Open"].iloc[-1])
    )

    # Calculate RSI even for daily period
    rsi_value = calculate_rsi(data)

    return {
        "company_name": company_name,
        "price": round(current_close, 2),
        "high": round(float(data["High"].iloc[-1]), 2),
        "low": round(float(data["Low"].iloc[-1]), 2),
        "change": round(float(data["Close"].iloc[-1] - data["Open"].iloc[-1]), 2),
        "percentage_change": round(percentage_change, 2),
        "rsi": round(rsi_value, 2),
    }


def short_period_analysis(data, company_name):
    """
    Analyze stock data for short periods (5d).

    Parameters:
        data (DataFrame): Stock price data
        company_name (str): Company name

    Returns:
        dict: Stock analysis data for short period
    """
    current_close = float(data["Close"].iloc[-1])
    first_open = float(data["Open"].iloc[0])

    # Find high and low for the entire period
    period_high = float(data["High"].max())
    period_low = float(data["Low"].min())

    percentage_change = calculate_percentage_change(current_close, first_open)

    # Calculate RSI for short period too, it will return 0 if not enough data
    rsi_value = calculate_rsi(data)

    return {
        "company_name": company_name,
        "price": round(current_close, 2),
        "high": round(period_high, 2),
        "low": round(period_low, 2),
        "change": round(current_close - first_open, 2),
        "percentage_change": round(percentage_change, 2),
        "rsi": round(rsi_value, 2),
    }


def monthly_analysis(data, company_name):
    """
    Analyze stock data for monthly period.

    Parameters:
        data (DataFrame): Stock price data
        company_name (str): Company name

    Returns:
        dict: Stock analysis data for monthly period
    """
    current_close = float(data["Close"].iloc[-1])
    first_open = float(data["Open"].iloc[0])

    # Find high and low for the entire period
    period_high = float(data["High"].max())
    period_low = float(data["Low"].min())

    percentage_change = calculate_percentage_change(current_close, first_open)

    # Calculate RSI for monthly and longer periods
    rsi_value = calculate_rsi(data)

    return {
        "company_name": company_name,
        "price": round(current_close, 2),
        "high": round(period_high, 2),
        "low": round(period_low, 2),
        "change": round(current_close - first_open, 2),
        "percentage_change": round(percentage_change, 2),
        "rsi": round(rsi_value, 2),
    }


def long_period_analysis(data, company_name):
    """
    Analyze stock data for long periods (3mo, 6mo, 1y, etc.)

    Parameters:
        data (DataFrame): Stock price data
        company_name (str): Company name

    Returns:
        dict: Stock analysis data for long period
    """
    current_close = float(data["Close"].iloc[-1])
    first_open = float(data["Open"].iloc[0])

    # Find high and low for the entire period
    period_high = float(data["High"].max())
    period_low = float(data["Low"].min())

    percentage_change = calculate_percentage_change(current_close, first_open)

    # Calculate RSI for monthly and longer periods
    rsi_value = calculate_rsi(data)

    return {
        "company_name": company_name,
        "price": round(current_close, 2),
        "high": round(period_high, 2),
        "low": round(period_low, 2),
        "change": round(current_close - first_open, 2),
        "percentage_change": round(percentage_change, 2),
        "rsi": round(rsi_value, 2),
    }


def get_stock_data(symbol: str, stock_period: str) -> dict:
    """
    Fetches stock data for a given symbol using yfinance and calculates the RSI value.

    Parameters:
        symbol (str): The stock symbol to fetch data for.
        stock_period (str): The period for fetching stock data. available options are: 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max

    Returns:
        dict A dictionary containing the current price, daily high, daily low, price change, and RSI value.
        If unable to fetch data, returns an error message.
    """
    global _last_yfinance_request_at
    cache_key = (symbol.upper(), stock_period)

    with _stock_data_lock:
        cached = _stock_data_cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < _STOCK_DATA_CACHE_TTL_SECONDS:
            print(f"Using cached yfinance data for {symbol} ({stock_period})")
            return cached[1].copy()

        try:
            wait = _MIN_YFINANCE_REQUEST_INTERVAL_SECONDS - (
                time.monotonic() - _last_yfinance_request_at
            )
            if wait > 0:
                time.sleep(wait)
            _last_yfinance_request_at = time.monotonic()

            for attempt in range(3):
                try:
                    data = yf.download(
                        symbol, period=stock_period, progress=False, threads=False
                    )
                    if data is None or data.empty or len(data) < 2:
                        error_msg = (
                            f"${symbol}: no price data found (period={stock_period})"
                        )
                        print(f"yfinance returned no usable data: {error_msg}")
                        return {"error": error_msg}

                    company = yf.Ticker(symbol)
                    company_name = company.info["longName"]

                    if stock_period == "1d":
                        result = daily_analysis(data, company_name)
                    elif stock_period == "5d":
                        result = short_period_analysis(data, company_name)
                    elif stock_period == "1mo":
                        result = monthly_analysis(data, company_name)
                    else:
                        result = long_period_analysis(data, company_name)

                    _stock_data_cache[cache_key] = (time.monotonic(), result.copy())
                    return result
                except Exception as error:
                    if not _is_rate_limit_error(error) or attempt == 2:
                        raise
                    delay = 2**attempt
                    print(
                        f"Yahoo Finance rate limit for {symbol}; retrying in {delay}s "
                        f"(attempt {attempt + 2}/3)"
                    )
                    time.sleep(delay)
            raise RuntimeError("Yahoo Finance retry loop ended unexpectedly")
        except Exception as error:
            error_msg = (
                f"${symbol}: possibly delisted; part of or all data missing "
                f"(period={stock_period}). Error: {error}"
            )
            print(f"yfinance request failed for {symbol} ({stock_period}): {error_msg}")
            return {"error": error_msg}


def merge_stock_data(reddit_analysis: dict, stock_period: str) -> dict:
    """
    Merges Reddit sentiment analysis with stock data using yfinance.

    Parameters:
        reddit_analysis (dict): A dictionary containing the sentiment analysis results.

    Returns:
        dict: Structured data containing the sentiment analysis results merged with the stock data, structured as follows:
    """
    enriched_data = {}

    for category, stocks in reddit_analysis.items():
        # if no data on specific stock was found skip it
        if stocks is None:
            continue

        enriched_data[category] = []

        for stock, details in stocks:
            stock_symbol = stock.replace("$", "")  # Remove $ sign from symbol
            stock_data = get_stock_data(stock_symbol, stock_period)

            if "error" in stock_data:
                # Handle the case where no data is found or stock is delisted
                enriched_data[category].append(
                    {
                        "symbol": stock,
                        "company_name": None,
                        "count": details["count"],
                        "sentiment": details["sentiment"],
                        "post": details["post"],
                        "price": None,
                        "high": None,
                        "low": None,
                        "change": None,
                        "percentage_change": None,
                        "rsi": None,
                        "error": stock_data["error"],
                    }
                )
            else:
                # Normal case with successful data retrieval
                enriched_data[category].append(
                    {
                        "symbol": stock,
                        "company_name": stock_data["company_name"],
                        "count": details["count"],
                        "sentiment": details["sentiment"],
                        "post": details["post"],
                        "price": stock_data["price"],
                        "high": stock_data["high"],
                        "low": stock_data["low"],
                        "change": stock_data["change"],
                        "percentage_change": stock_data["percentage_change"],
                        "rsi": stock_data["rsi"],
                    }
                )

    return enriched_data

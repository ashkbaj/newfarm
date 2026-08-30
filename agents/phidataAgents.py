import os

from phi.agent import Agent
from phi.model.groq import Groq
from phi.tools.yfinance import YFinanceTools
from phi.tools.duckduckgo import DuckDuckGo
import os
import dotenv
from groq import Groq


dotenv.load_dotenv()

websearchagent = Agent(
    name="Web Search Tool Agent",
    role="you search the web for the information",
    tools=[DuckDuckGo()],
    model=Groq(id="openai/gpt-oss-20b"),
    instructions=["Always include sources"],
    show_tool_calls=True,
    markdown=True,
)



stock_analyzer_agent = Agent(
    name="Stock Analysis Tool AI Agent",
    role="You are world's best stock analyst. You provide buy sell or hold recommendations for the stock",
    tools=[DuckDuckGo(), YFinanceTools(stock_price=True, analyst_recommendations=True, technical_indicators=True)],
    model=Groq(id="openai/gpt-oss-20b"),
    instructions=["Always include sources", "Do not update or modify anything on my system", "Based on Technical and fundamental analysis give a buy/sell/hold recommendation as final verdict"],
    show_tool_calls=True,
    markdown=True,

)

websearchagent.print_response("Who is the longest serving prime minister of india")
#stock_analyzer_agent.print_response("Give me recommendation for TSLA")

#websearchagent.print_response("Which was the toughest paper in 2025 10th board CBSE exams, explain why it was considered tough")






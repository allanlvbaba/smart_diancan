"""
实现LangChain中各个工具的定义（定义三个工具、工具一：实现常规问题的对话回答 工具二：实现菜品查询问题对话 工具三：实现距离范围配送问题对话）
"""

import os
from langchain.tools import tool
from langchain_core.tools import ToolException

from tools.pinecone_tool import search_menu_items_with_ids
from tools.amap_tool import check_delivery_range
from typing import Dict, Any

from tools.llm_tool import call_llm


def load_template(template_name: str):
    project_root = os.path.dirname(os.path.dirname(__file__))
    template_file = os.path.join(project_root, "prompt", f"{template_name}.txt")

    with open(template_file, "r", encoding="utf-8") as f:
        return f.read().strip()


@tool
def general_inquiry(query: str, context: str) -> str:
    """
        常规问询工具

        处理用户的一般性问题，包括但不限于：
        - 餐厅介绍和服务信息
        - 营业时间和联系方式
        - 优惠活动和会员服务
        - 其他非菜品相关的咨询

        Args:
            query: 用户的问询内容
            context: 可选的上下文信息，用于提供更精准的回复

        Returns:
            str: 针对用户问询的智能回复

        Raises:
            ToolException: 当处理查询时发生错误
        """

    try:
        # 1. 加载提示词模版
        template = load_template("general_inquiry")

        # 2. 处理输入问题
        full_query = f"当前提供的上下文:{context} \\n 用户问题: {query}" if context else f"用户问题: {query}"

        response = call_llm(full_query, template)

        return response
    except Exception as e:
        raise ToolException(f"常规问询处理失败: {str(e)}")


@tool
def menu_inquiry(query: str) -> Dict[str, Any]:
    """
    智能菜品咨询工具

    专门处理与菜品相关的所有查询，包括：
    - 菜品介绍和详细信息
    - 价格和营养信息
    - 菜品推荐和搭配建议
    - 过敏原和饮食限制相关问题
    - 菜品可用性和特色介绍

    该工具会自动通过语义搜索找到最相关的菜品信息，然后基于这些信息回答用户问题。

    Args:
        query: 用户关于菜品的具体问题

    Returns:
        Dict[str, Any]: 包含推荐建议和菜品ID的字典
        {
            "recommendation": "基于菜品信息的推荐建议",
            "menu_ids": ["菜品ID1", "菜品ID2"]
        }

    Raises:
        ToolException: 当处理菜品查询时发生错误
    """
    # 1.加载提示词模版
    try:
        template = load_template("menu_inquiry")

        # 2. 语义检索
        similar_result = search_menu_items_with_ids(query, 2)

        # 3.构建菜品的查询
        if similar_result["contents"]:
            menu_context = "\n".join([f"- {content}" for content in similar_result["contents"]])
            full_query = f"用户问题:{query}\n\n 当前提供的菜品信息：\n{menu_context}\n\n请基于以上菜品信息回答用户的问题."
        else:
            full_query = f"用户问题：{query}\n\n抱歉，没有找到相关的菜品信息,请基于一般菜谱回答用户问题."

        # 4. 调用模型
        response = call_llm(full_query, template)

        return {
            "recommendation": response,
            "menu_ids": similar_result["ids"]
        }
    except Exception as e:
        raise ToolException(f"菜品咨询处理失败: {str(e)}")


@tool
def delivery_check_tool(address: str, travel_mode: str) -> str:
    """
    配送范围检查工具

    检查指定地址是否在配送范围内，并提供距离信息。

    Args:
        address: 配送地址
        travel_mode: 距离计算方式 (1=步行距离, 2=骑行距离, 3=驾车距离)

    Returns:
        str: 配送检查结果的格式化信息

    Raises:
        ToolException: 当配送检查失败时
    """

    # 调用配送检查功能
    try:
        result = check_delivery_range(address, travel_mode)

        MODE_MAPPING = {
            "1": "步行距离",
            "2": "骑行距离",
            "3": "驾车距离",

        }

        if result["status"] == "success":
            status_text = "✅ 可以配送" if result["in_range"] else "❌ 超出配送范围"

            response = f"""
        配送信息查询结果：

        配送地址：{result['formatted_address']}
        配送距离：{result['distance']}公里 ({MODE_MAPPING[travel_mode]})
        配送状态：{status_text}
                    """.strip()

        else:
            response = f"❌ 配送查询失败：{result['message']}"

        return response
    except  Exception as e:
        raise ToolException(f"配送检查失败: {str(e)}")


if __name__ == "__main__":
    # 测试工具功能
    print("=" * 60)
    print("MCP工具测试")
    print("=" * 60)

    # 测试常规问询工具
    print("\n1. 测试常规问询工具:")
    try:
        result1 = general_inquiry.invoke({"query": "你们餐厅的营业时间是什么时候？", "context": ""})
        print(f"回复: {result1}")
    except Exception as e:
        print(f"错误: {e}")

    # 测试菜品咨询工具
    print("\n2. 测试智能菜品咨询工具:")
    try:
        result2 = menu_inquiry.invoke({"query": "推荐一些适合减肥的菜品"})
        print(f"推荐建议: {result2.get('recommendation', '无推荐')}")
        print(f"菜品ID: {result2.get('menu_ids', [])}")
    except Exception as e:
        print(f"错误: {e}")
    #
    # # 测试配送检查工具
    print("\n3. 测试配送检查工具:")
    try:
        result3 = delivery_check_tool.invoke({"address": "北京清华大学", "travel_mode": "2"})
        print(f"回复: {result3}")
    except Exception as e:
        print(f"错误: {e}")

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
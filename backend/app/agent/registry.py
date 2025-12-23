from app.agent.graph import agent_app as gastro_agent_app
from app.agent.tools import get_tenant_config
from app.domain.models import BusinessType


async def get_agent_app(tenant_id: str):
    tenant = await get_tenant_config(tenant_id)
    if not tenant:
        return gastro_agent_app
    business_type = tenant.business_type
    if business_type in {BusinessType.GASTRONOMY, BusinessType.RETAIL}:
        return gastro_agent_app
    if business_type in {BusinessType.DRIVING_SCHOOL, BusinessType.SERVICES, BusinessType.CRAFTSMANSHIP}:
        return gastro_agent_app
    return gastro_agent_app

"""Straight-duct pressure contribution for one verified terminal operating point."""
import math

import fluids.core as core

from . import network


def point(flow_L_s,diameter_m,length_m,density,viscosity,roughness,dz):
    values=(flow_L_s,diameter_m,length_m,density,viscosity,roughness,dz)
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values) or min(values[:5])<=0 or roughness<0 or roughness/diameter_m>=.05:raise ValueError('Finite supported positive straight-friction quantities required')
    flow=flow_L_s/1000;area=math.pi*diameter_m**2/4;velocity=flow/area;re=core.Reynolds(V=velocity,D=diameter_m,rho=density,mu=viscosity)
    base=dict(flow_L_s=flow_L_s,flow_m3_s=flow,velocity_m_s=velocity,reynolds=re,relative_roughness=roughness/diameter_m,
        signed_geometric_rho_g_dz_Pa=density*network.GRAVITY*dz)
    if not all(math.isfinite(v) for v in (flow,area,velocity,re,base['signed_geometric_rho_g_dz_Pa'])) or min(flow,area,velocity,re)<=0:raise ValueError('Derived straight-friction quantities outside numerical range')
    if 2000<=re<4000:return dict(base,status='pending',darcy_friction_factor=None,straight_friction_Pa=None,regime='transitional model unsupported;source-backed method required')
    factor,regime=network.friction_factor(re,roughness/diameter_m);loss=core.dP_from_K(core.K_from_f(factor,length_m,diameter_m),density,velocity)
    if not all(math.isfinite(v) for v in (velocity,re,factor,loss,base['signed_geometric_rho_g_dz_Pa'])) or loss<0:raise ValueError('Straight-friction result outside numerical range')
    return dict(base,status='calculated',darcy_friction_factor=factor,straight_friction_Pa=loss,regime=regime)

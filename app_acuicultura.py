import streamlit as st
import pandas as pd
import geopandas as gpd
import folium
from streamlit_folium import st_folium
import plotly.express as px
import io

# ---------------------------------------------------------
# CONFIGURACIÓN DE PÁGINA
# ---------------------------------------------------------
st.set_page_config(page_title="Dashboard Producción Mitílidos y Concesiones", layout="wide")

st.title("Dashboard de Acuicultura - Mitílidos (Concesiones y Desembarques)")

# ---------------------------------------------------------
# 1. CARGA DE DATOS DE DESEMBARQUE / PRODUCCIÓN (ROBUSTA)
# ---------------------------------------------------------
@st.cache_data
def cargar_datos_produccion():
    try:
        with open("Desembarque-total-por-region-2025.xlsx", "rb") as f:
            file_bytes = io.BytesIO(f.read())
        df = pd.read_excel(file_bytes)
        return df
    except Exception as e:
        st.warning(f"No se pudo cargar el archivo Excel de desembarques: {e}")
        return pd.DataFrame()

df_prod = cargar_datos_produccion()

# ---------------------------------------------------------
# 2. CONEXIÓN Y FILTRADO ESTRICTO DESDE EL SERVICIO WEB DE SUBPESCA
# ---------------------------------------------------------
@st.cache_data
def cargar_concesiones_mitilidos_desde_web():
    url_servicio = "https://geoportal.subpesca.cl/server/rest/services/IDE_PUBLICO/SRMPUB_ACUICULTURA/MapServer/0/query?where=1%3D1&outFields=*&f=geojson"
    try:
        gdf_concesiones = gpd.read_file(url_servicio)
        
        # Identificar dinámicamente la columna de región del servicio de Subpesca
        row_dict = gdf_concesiones.iloc[0].to_dict() if not gdf_concesiones.empty else {}
        col_region = next((k for k in row_dict.keys() if any(x in k.lower() for x in ['regi', 'region', 'c_reg'])), None)
        col_titular = next((k for k in row_dict.keys() if any(x in k.lower() for x in ['titular', 'nombre_tit', 'titul'])), None)
        col_pert = next((k for k in row_dict.keys() if any(x in k.lower() for x in ['pert', 'solicitud', 'n_per'])), None)
        col_codigo = next((k for k in row_dict.keys() if any(x in k.lower() for x in ['codigo', 'centro', 'cod_cen'])), None)
        col_especie = next((k for k in row_dict.keys() if any(x in k.lower() for x in ['especie', 'recurso'])), None)

        # 1. Filtro estricto para cholga, chorito y choro en cualquier columna de especies/recursos
        condicion_mitilidos = gdf_concesiones.apply(
            lambda row: row.astype(str).str.contains(
                'CHOLGA|CHORITO|CHORO', case=False, na=False
            ).any(), 
            axis=1
        )
        gdf_mitilidos = gdf_concesiones[condicion_mitilidos].copy()
        
        # 2. Filtro estricto para la X Región (usando la columna de región si existe, o acotando estrictamente por latitud/longitud de Los Lagos)
        if col_region:
            # Si encuentra la columna de región, filtra de manera limpia
            mask_x = gdf_mitilidos[col_region].astype(str).str.contains('X|LOS LAGOS|10', case=False, na=False)
            gdf_mitilidos = gdf_mitilidos[mask_x].copy()
        else:
            # Filtro geográfico exacto para la Región de Los Lagos (Latitud entre -40.5 y -44.0, Longitud entre -72.0 y -75.0)
            gdf_mitilidos['temp_lat'] = gdf_mitilidos.geometry.centroid.y
            gdf_mitilidos['temp_lon'] = gdf_mitilidos.geometry.centroid.x
            gdf_mitilidos = gdf_mitilidos[
                (gdf_mitilidos['temp_lat'] >= -44.0) & (gdf_mitilidos['temp_lat'] <= -40.5) &
                (gdf_mitilidos['temp_lon'] >= -75.0) & (gdf_mitilidos['temp_lon'] <= -72.0)
            ].copy()

        # Mapeo de campos limpios
        gdf_mitilidos['Titular_Limpio'] = gdf_mitilidos[col_titular].fillna('No Especificado').astype(str) if col_titular else 'No Especificado'
        gdf_mitilidos['Pert_Limpio'] = gdf_mitilidos[col_pert].fillna('No Especificado').astype(str) if col_pert else 'No Especificado'
        gdf_mitilidos['Codigo_Limpio'] = gdf_mitilidos[col_codigo].fillna('S/C').astype(str) if col_codigo else 'S/C'
        gdf_mitilidos['Especie_Limpia'] = gdf_mitilidos[col_especie].fillna('Mitílidos').astype(str) if col_especie else 'Mitílidos'
        
        return gdf_mitilidos
    except Exception as e:
        st.warning(f"No se pudo conectar al servicio web de Subpesca: {e}")
        return gpd.GeoDataFrame()

with st.spinner("Conectando con Subpesca y filtrando estrictamente mitílidos en la X Región..."):
    gdf_mitilidos = cargar_concesiones_mitilidos_desde_web()

# ---------------------------------------------------------
# ESTRUCTURA DE PESTAÑAS (TABS)
# ---------------------------------------------------------
tab_mapa, tab_empresas, tab_desembarque = st.tabs([
    "🗺️ Mapa Interactivo", 
    "🏢 Participación por Empresas", 
    "📊 Desembarque X Región"
])

# =========================================================
# PESTAÑA 1: MAPA INTERACTIVO
# =========================================================
with tab_mapa:
    st.subheader("Mapa Interactivo: Concesiones de Cholga, Chorito y Choro (X Región)")

    lat_centro, lon_centro = -42.25, -73.75 
    m = folium.Map(location=[lat_centro, lon_centro], zoom_start=8)

    if not gdf_mitilidos.empty:
        capa_concesiones = folium.FeatureGroup(name="Concesiones de Mitílidos (X Región)")
        
        for idx, row in gdf_mitilidos.iterrows():
            geom = row.geometry
            if geom is not None and not geom.is_empty:
                centroid = geom.centroid
                lat, lon = centroid.y, centroid.x
                
                popup_html = f"""
                <div style="font-family: Arial; font-size: 12px; width: 250px;">
                    <b>Centro de Cultivo (Mitílidos)</b><br>
                    <b>Nombre de Titular:</b> {row['Titular_Limpio']}<br>
                    <b>N° Pert:</b> {row['Pert_Limpio']}<br>
                    <b>Código de Centro:</b> {row['Codigo_Limpio']}<br>
                    <b>Especies:</b> {row['Especie_Limpia']}
                </div>
                """
                
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=4,
                    color='purple',
                    fill=True,
                    fill_color='purple',
                    fill_opacity=0.7,
                    popup=folium.Popup(popup_html, max_width=270)
                ).add_to(capa_concesiones)
                
        capa_concesiones.add_to(m)

    folium.LayerControl().add_to(m)
    st_folium(m, width=1200, height=600, returned_objects=[])

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Total Concesiones (X Región)", len(gdf_mitilidos))
    with col2:
        st.metric("Filtro Activo", "Cholga, Chorito y Choro - X Región")

# =========================================================
# PESTAÑA 2: PARTICIPACIÓN POR EMPRESAS / TITULARES
# =========================================================
with tab_empresas:
    st.subheader("Análisis de Participación por Titular / Empresa (X Región)")

    if not gdf_mitilidos.empty:
        df_empresas = (
            gdf_mitilidos['Titular_Limpio']
            .value_counts()
            .reset_index()
        )
        df_empresas.columns = ['Titular / Empresa', 'Cantidad de Concesiones']
        
        total_concesiones = len(gdf_mitilidos)
        df_empresas['Porcentaje (%)'] = (df_empresas['Cantidad de Concesiones'] / total_concesiones) * 100
        df_empresas['Porcentaje (%)'] = df_empresas['Porcentaje (%)'].round(2)

        # Índice comenzando desde 1
        df_empresas.index = df_empresas.index + 1

        st.metric("Total de Titulares Distintos (X Región)", len(df_empresas))

        st.markdown("---")

        col_grafico, col_tabla = st.columns([1, 1])

        with col_grafico:
            st.markdown("### Top Empresas con Mayor Número de Concesiones")
            top_n = st.slider("Seleccionar Top Empresas:", min_value=5, max_value=30, value=15)
            df_top = df_empresas.head(top_n)

            fig = px.bar(
                df_top,
                x='Cantidad de Concesiones',
                y='Titular / Empresa',
                orientation='h',
                text='Porcentaje (%)',
                color='Cantidad de Concesiones',
                color_continuous_scale='Purples',
                labels={'Porcentaje (%)': 'Participación %'}
            )
            fig.update_traces(texttemplate='%{text}%', textposition='outside')
            fig.update_layout(yaxis={'categoryorder': 'total ascending'}, height=520)
            st.plotly_chart(fig, use_container_width=True)

        with col_tabla:
            st.markdown("### Tabla Completa de Participación")
            st.dataframe(
                df_empresas,
                use_container_width=True,
                height=520
            )
    else:
        st.warning("No hay información de concesiones disponible para la X Región.")

# =========================================================
# PESTAÑA 3: DESEMBARQUE X REGIÓN (CHORITO, CHOLGA, CHORO)
# =========================================================
with tab_desembarque:
    st.subheader("Análisis de Desembarques - X Región (Chorito, Cholga y Choro)")

    if not df_prod.empty:
        mask_mitilidos = df_prod['ESPECIE'].astype(str).str.contains('CHOLGA|CHORITO|CHORO', case=False, na=False)
        df_x = df_prod[mask_mitilidos][['ESPECIE', 'X', 'Total']].copy()

        if not df_x.empty:
            st.markdown("### Resumen de Desembarques en la X Región (Toneladas)")
            
            st.dataframe(
                df_x.rename(columns={'ESPECIE': 'Especie', 'X': 'Desembarque X Región (Ton)', 'Total': 'Total Nacional (Ton)'}),
                use_container_width=True,
                hide_index=True
            )

            fig_desc = px.bar(
                df_x,
                x='ESPECIE',
                y='X',
                color='ESPECIE',
                title="Desembarque Total en la X Región por Especie",
                labels={'X': 'Toneladas', 'ESPECIE': 'Especie'}
            )
            st.plotly_chart(fig_desc, use_container_width=True)
        else:
            st.warning("No se encontraron registros para las especies solicitadas en el archivo.")
    else:
        st.warning("No se pudo cargar el archivo de desembarques.")
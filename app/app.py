import dash
from dash import dcc, html, dash_table, Input, Output, State, callback, no_update
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import base64
import io
from datetime import datetime, timedelta

# Инициализация приложения
app = dash.Dash(__name__, suppress_callback_exceptions=True)
server = app.server

# Добавляем CSS стили для grid и индикаторов
app.layout = html.Div([
    # Заголовок
    html.H1("🚚 Анализ обработки заказов транспортной компании", 
            style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': '30px'}),
    
    # Загрузка файла
    html.Div([
        dcc.Upload(
            id='upload-data',
            children=html.Div([
                '📁 Перетащите CSV файл сюда или ',
                html.A('выберите файл')
            ]),
            style={
                'width': '100%', 
                'height': '80px', 
                'lineHeight': '60px',
                'borderWidth': '2px', 
                'borderStyle': 'dashed', 
                'borderRadius': '10px',
                'textAlign': 'center', 
                'margin': '20px auto',
                'display': 'flex',
                'alignItems': 'center',
                'justifyContent': 'center',
                'cursor': 'pointer'
            },
            multiple=False
        ),
        html.Div(id='output-data-upload')  # Для отладки
    ], style={'width': '60%', 'margin': '20px auto', 'textAlign': 'center'}),
    
    # Выбор периода
    html.Div([
        html.Label("📅 Период анализа:", style={'fontWeight': 'bold', 'fontSize': '16px'}),
        dcc.Dropdown(
            id='period-selector',
            options=[
                {'label': 'Неделя', 'value': 'week'},
                {'label': 'Месяц', 'value': 'month'},
                {'label': 'Квартал', 'value': 'quarter'}
            ],
            value='week',
            style={'width': '250px', 'margin': '10px auto', 'display': 'block'}
        )
    ], style={'margin': '20px auto', 'width': '300px'}),
    
    # Индикаторы KPI
    html.Div(id='kpi-container', style={'display': 'none'}),
    
    # Графики
    html.Div(id='charts-container', style={'display': 'none'}),
    
    # Таблица
    html.Div(id='table-container', style={'display': 'none'})
], style={'fontFamily': 'Arial, sans-serif', 'padding': '20px', 'maxWidth': '1400px', 'margin': '0 auto'})

# CSS стили для индикаторов
app.index_string = '''
<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        {%css%}
        <style>
            .indicator {
                padding: 25px;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                border-radius: 15px;
                text-align: center;
                color: white;
                box-shadow: 0 4px 15px rgba(0,0,0,0.1);
                transition: transform 0.3s ease;
            }
            .indicator:hover {
                transform: translateY(-5px);
            }
            .indicator h4 {
                font-size: 2.5em;
                margin: 0;
                font-weight: bold;
            }
            .indicator p {
                margin: 5px 0 0 0;
                opacity: 0.9;
            }
        </style>
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
'''

@callback(
    Output('output-data-upload', 'children'),
    Input('upload-data', 'contents'),
    State('upload-data', 'filename'),
    prevent_initial_call=True
)
def debug_upload(contents, filename):
    """Отладочный callback для проверки загрузки"""
    if contents:
        return html.Div(f'✅ Файл загружен: {filename}', style={'color': 'green', 'fontWeight': 'bold'})
    return ''

@app.callback(
    [Output('kpi-container', 'children'),
     Output('kpi-container', 'style'),
     Output('charts-container', 'children'),
     Output('charts-container', 'style'),
     Output('table-container', 'children'),
     Output('table-container', 'style')],
    [Input('upload-data', 'contents'),
     Input('period-selector', 'value')],
    [State('upload-data', 'filename')],
    prevent_initial_call=True
)
def update_dashboard(contents, period, filename):
    if not contents:
        return no_update, no_update, no_update, no_update, no_update, no_update
    
    content_type, content_string = contents.split(',')
    decoded = base64.b64decode(content_string)
    
    try:
        df = pd.read_csv(io.StringIO(decoded.decode('utf-8')))
        print(f"✅ Данные загружены: {len(df)} строк, колонки: {list(df.columns)}")
    except Exception as e:
        print(f"❌ Ошибка чтения файла: {e}")
        return (
            html.Div("❌ Ошибка чтения CSV файла", style={'color': 'red', 'textAlign': 'center'}),
            {'display': 'block'},
            html.Div(""),
            {'display': 'none'},
            html.Div(""),
            {'display': 'none'}
        )
    
    if len(df) == 0:
        return (
            html.Div("📭 Файл пустой"),
            {'display': 'block'},
            html.Div(""),
            {'display': 'none'},
            html.Div(""),
            {'display': 'none'}
        )
    
    # Обработка данных
    required_cols = ['order_date', 'status', 'city_from', 'processing_time_hours', 
                    'is_on_time', 'order_value', 'weight_kg', 'delivery_cost']
    
    # Заполняем отсутствующие колонки значениями по умолчанию
    for col in required_cols:
        if col not in df.columns:
            if col == 'order_date':
                df[col] = pd.date_range(start='2025-01-01', periods=len(df), freq='D')
            elif col in ['processing_time_hours', 'weight_kg', 'delivery_cost']:
                df[col] = 10.0
            elif col == 'is_on_time':
                df[col] = True
            elif col == 'order_value':
                df[col] = 50000
            else:
                df[col] = 'Unknown'
    
    df['order_date'] = pd.to_datetime(df['order_date'])
    
    # Период агрегации
    if period == 'week':
        df['period'] = df['order_date'].dt.to_period('W').astype(str)
    elif period == 'month':
        df['period'] = df['order_date'].dt.to_period('M').astype(str)
    else:
        df['period'] = df['order_date'].dt.to_period('Q').astype(str)
    
    # KPI индикаторы
    total_orders = f"{len(df):,}".replace(',', ' ')
    avg_processing = f"{df['processing_time_hours'].mean():.1f} ч"
    on_time_rate = f"{df['is_on_time'].mean()*100:.1f}%"
    avg_value = f"{df['order_value'].mean():,.0f} руб".replace(',', ' ')
    
    kpi_div = html.Div([
        html.Div([html.H4(total_orders), html.P("Всего заказов")], className='indicator'),
        html.Div([html.H4(avg_processing), html.P("Время обработки")], className='indicator'),
        html.Div([html.H4(on_time_rate), html.P("Вовремя")], className='indicator'),
        html.Div([html.H4(avg_value), html.P("Стоимость заказа")], className='indicator'),
    ], style={'display': 'grid', 'gridTemplateColumns': 'repeat(auto-fit, minmax(250px, 1fr))', 'gap': '20px', 'margin': '20px'})
    
    # Графики (упрощенные версии)
    trend_fig = px.line(
        df.groupby('period').size().reset_index(name='count'),
        x='period', y='count', title='Динамика заказов'
    )
    
    status_fig = px.pie(df['status'].value_counts().reset_index(), 
                       values='count', names='status', title='Статусы')
    
    city_fig = px.bar(
        df.groupby('city_from')['processing_time_hours'].mean().reset_index().head(10),
        x='city_from', y='processing_time_hours', title='Время по городам'
    )
    
    charts_div = html.Div([
        dcc.Graph(figure=trend_fig, style={'gridColumn': 'span 2'}),
        dcc.Graph(figure=status_fig),
        dcc.Graph(figure=city_fig, style={'gridColumn': 'span 2'}),
    ], style={'display': 'grid', 'gridTemplateColumns': 'repeat(2, 1fr)', 'gap': '20px'})
    
    # Таблица
    table_div = html.Div([
        html.H3("📋 Детали заказов"),
        dash_table.DataTable(
            data=df.head(50).to_dict('records'),
            columns=[{'name': col, 'id': col} for col in df.columns[:8]],
            page_size=10,
            style_cell={'textAlign': 'left', 'padding': '8px'},
            style_data={'height': 'auto'},
            style_header={'backgroundColor': '#2c3e50', 'color': 'white'}
        )
    ])
    
    return (
        kpi_div, {'display': 'block'},
        charts_div, {'display': 'block'},
        table_div, {'display': 'block'}
    )

if __name__ == '__main__':
    app.run(
        debug=True,
        port=8050,
        host='127.0.0.1'  # Добавьте для явного указания хоста
    )

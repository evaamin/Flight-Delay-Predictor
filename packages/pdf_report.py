from io import BytesIO

import matplotlib
matplotlib.use('Agg')          # no display, and no GUI toolkit to find
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter,landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph,Table, TableStyle,Spacer,Flowable, PageBreak,Image
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

from streamlit import elements

from packages import theme
from packages.plot_data import df_delays, short_label


# The two charts below are drawn with matplotlib rather than reused from
# plot_data, which builds Plotly figures. Turning a Plotly figure into a PNG
# needs Kaleido, and Kaleido 1.x drives a real headless Chrome: on Streamlit
# Cloud that meant apt-installing chromium, which pulls 291 packages including
# libnss-mdns -- and that rewrites /etc/nsswitch.conf and stalls DNS for
# ordinary hostnames, which broke every live feed in the app. matplotlib is
# already a dependency, renders in-process, and costs about 86 MB against
# Chrome's 1.3 GB. The screen still uses the Plotly versions; these mirror
# them for print.

def _png(fig):
    """A matplotlib figure as PNG bytes, closed so nothing accumulates."""
    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight',
                facecolor='white')
    plt.close(fig)
    buf.seek(0)
    return buf


def delays_over_time_png(summary, top_n=5):
    """Monthly 15+ minute delays for the leading carriers -- the print twin of
    plot_data.yearly_airline_delays, same data and the same palette slots."""
    dated = df_delays.copy()
    dated['date'] = pd.to_datetime(dated[['year', 'month']].assign(day=1))
    monthly = (dated.groupby(['date', 'carrier_label'])[['del15']]
                    .sum().reset_index())

    chosen = [c for c in summary['carrier_label'][:top_n]
              if not monthly[monthly.carrier_label == c].empty]
    palette = theme.assign_colors(chosen, theme.carrier_slots(df_delays),
                                  'light')

    fig, ax = plt.subplots(figsize=(9, 3.6))
    for carrier in chosen:
        d = monthly[monthly.carrier_label == carrier]
        ax.plot(d['date'], d['del15'], linewidth=1.8,
                color=palette[carrier], label=short_label(carrier))
    ax.set_title('DELAYS OVER TIME · TOP 5 HERE', fontsize=13,
                 fontweight='bold', color='#111111', pad=26)
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, 1.13), ncol=len(chosen),
              frameon=False, fontsize=8)
    ax.spines[['top', 'right']].set_visible(False)
    ax.spines[['left', 'bottom']].set_color('#c3c2b7')
    ax.grid(axis='y', color='#e1e0d9', linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(colors='#898781', labelsize=8)
    ax.yaxis.set_major_formatter(lambda v, _: f'{v:,.0f}')
    return _png(fig)


def weather_heatmap_png():
    """Weather share of delays by month and year -- the print twin of
    plot_data.month_delay_heatmap, on the same sequential blue."""
    d = df_delays.copy()
    d['weather_ratio'] = d['weather_ct'] / d['del15']
    monthly = (d.groupby(['year', 'month'])['weather_ratio'].mean()
                .unstack('month').reindex(columns=range(1, 13)))
    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                   'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

    cmap = LinearSegmentedColormap.from_list('seq', theme.sequential('light'))
    fig, ax = plt.subplots(figsize=(9, 3.4))
    mesh = ax.imshow(monthly.to_numpy(), aspect='auto', cmap=cmap,
                     origin='lower')
    ax.set_xticks(range(12), month_names, fontsize=8)
    ax.set_yticks(range(len(monthly.index)), monthly.index, fontsize=8)
    ax.set_xlabel('Month', fontsize=9, color='#52514e')
    ax.set_ylabel('Year', fontsize=9, color='#52514e')
    ax.tick_params(colors='#898781')
    for side in ax.spines.values():
        side.set_visible(False)
    bar = fig.colorbar(mesh, ax=ax, fraction=0.03, pad=0.02)
    bar.ax.tick_params(labelsize=7, colors='#898781')
    bar.outline.set_visible(False)
    return _png(fig)

 # A custom Flowable to create a rounded card with content.
class RoundedCard(Flowable):
   
    def __init__(self, content, width, height):
        super().__init__()
        self.content = content
        self.width = width
        self.height = height

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        self.canv.setStrokeColor(colors.HexColor("#DDDDD5"))
        self.canv.setFillColor(colors.white)
        self.canv.setLineWidth(1)

        self.canv.roundRect(
            0, 0, self.width, self.height,
            10, stroke=1, fill=1
        )

        y = self.height - 14

        for paragraph in self.content:
            _, paragraph_height = paragraph.wrap(self.width - 28, self.height)
            y -= paragraph_height
            paragraph.drawOn(self.canv, 14, y)
            y -= 5



def draw_airline_chart(canvas, summary):
    canvas.setFont("Helvetica-Bold", 19)
    canvas.setFillColor(colors.HexColor("#111111"))
    canvas.drawString(0, 170, "Delay rate by airline")

    canvas.setFont("Helvetica", 11)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawRightString(348, 170, "Share of arrivals 15+ min late")

    best_rate = summary["delay_rate"].min()
    worst_rate = summary["delay_rate"].max()
    y = 150

    for _, row in summary.iterrows():
        rate = row["delay_rate"]

        canvas.setFillColor(colors.HexColor("#333333"))
        canvas.setFont("Helvetica", 9)
        airline_name = row["carrier_label"].split(" (")[0]
        canvas.drawString(0, y, airline_name)

        bar_width = (rate / worst_rate) * 210

        if rate == best_rate:
            canvas.setFillColor(colors.HexColor("#16833B"))
        elif rate == worst_rate:
            canvas.setFillColor(colors.HexColor("#D33B3B"))
        else:
            canvas.setFillColor(colors.HexColor("#2878C8"))

        canvas.roundRect(105, y - 2, bar_width, 10, 5, fill=1, stroke=0)

        if rate == best_rate:
          canvas.setFillColor(colors.HexColor("#16833B"))
          canvas.setFont("Helvetica-Bold", 10)
          canvas.drawRightString(720, y, f"✓ best · {rate:.1%}")

        elif rate == worst_rate:
          canvas.setFillColor(colors.HexColor("#D33B3B"))
          canvas.setFont("Helvetica-Bold", 10)
          canvas.drawRightString(720, y, f"△ worst · {rate:.1%}")

        else:
           canvas.setFillColor(colors.HexColor("#555555"))
           canvas.setFont("Helvetica", 10)
           canvas.drawRightString(620, y, f"{rate:.1%}")

        y -= 14

class AirlineChart(Flowable):

    def __init__(self, summary):
        super().__init__()
        self.summary = summary
    def wrap(self, availWidth, availHeight):
        return availWidth, 200

    def draw(self):
        draw_airline_chart(self.canv, self.summary)

def draw_delay_causes(canvas, shares):
    data = shares.mean().reset_index()
    data.columns = ["cause", "share"]
    data = data.sort_values("share", ascending=False)
    canvas.setFont("Helvetica-Bold", 19)
    canvas.drawString(0, 245, "Why flights are delayed")

    canvas.setFont("Helvetica", 11)
    canvas.setFillColorRGB(0.35, 0.35, 0.35)
    canvas.drawString(0, 225, "Average share of delays, across carriers")
    bar_x = 75
    #bar_width = 300
    row_y = 185
    canvas.setFont("Helvetica", 11)
    max_share = data["share"].max()
    for _, row in data.iterrows():
        width = (row["share"] / max_share) * 360

        canvas.setFillColorRGB(0.16, 0.47, 0.78)
        canvas.rect(bar_x, row_y, width, 13, fill=1, stroke=0)

        canvas.setFillColorRGB(0.07, 0.07, 0.07)
        canvas.drawString(0, row_y, row["cause"])

        canvas.drawRightString(
            680,
            row_y,
            f'{row["share"]:.0%}'
)
        row_y -= 30

class DelayCausesChart(Flowable):
    def __init__(self, shares):
        super().__init__()
        self.shares = shares

    def wrap(self, availWidth, availHeight):
        return availWidth,220

    def draw(self):
        draw_delay_causes(self.canv, self.shares)

# Function to create a PDF report for flight delays based on the given scope (airport and month)
def create_pdf(scope,summary, kpi_data,shares):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), rightMargin=36, leftMargin=36)
    styles = getSampleStyleSheet()

    report_label = ParagraphStyle(
    "ReportLabel",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=11,
    textColor=colors.HexColor("#2878C8"),
    alignment=1,
)

    airport_title = ParagraphStyle(
    "AirportTitle",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=23,
    textColor=colors.HexColor("#111111"),
    alignment=1,
    leading=30,
)
    styles["Title"].textColor = colors.HexColor("#2878C8")
    styles["Title"].fontName = "Helvetica-Bold"
    card_label = ParagraphStyle(
    "CardLabel",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=10,
    textColor=colors.HexColor("#555555")

)
    card_value = ParagraphStyle(
    "CardValue",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=24,
    textColor=colors.HexColor("#111111"),
    leading=28,
)
    card_detail = ParagraphStyle(
    "CardDetail",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=10,
    textColor=colors.HexColor("#111111"),
)
    card_tag = ParagraphStyle(
    "CardTag",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=10,
    textColor=colors.HexColor("#16833B"),
)
    card_tag_red = ParagraphStyle(
    "CardTagRed",
    parent=card_tag,
    textColor=colors.HexColor("#D33B3B"),
)
    centered_style = ParagraphStyle(
    "Centered",
    parent=styles["Normal"],
    alignment=1
)
    elements = []
    elements.append(
    Paragraph("FLIGHT DELAY PREDICTOR · AIRPORT REPORT", report_label)
)

    location, airport_name = scope.split(": ", 1)

    elements.append(
    Paragraph(
        f"Airport: {location}:<br/>{airport_name}",
        airport_title
    )
)

    
    

    best_card = RoundedCard(
    [
        Paragraph("Best · Delay rate", card_label),
        Paragraph(kpi_data["best_rate"], card_value),
        Paragraph(kpi_data["best_airline"], card_detail),
        Paragraph("✓ most reliable", card_tag),
    ],
    width=168,
    height=140
)
    worst_card = RoundedCard(
    [
        Paragraph("Worst · Delay rate", card_label),
        Paragraph(kpi_data["worst_rate"], card_value),
        Paragraph(kpi_data["worst_airline"], card_detail),
        Paragraph("! least reliable", card_tag_red),
    ],
    width=168,
    height=140
)

    delay_card = RoundedCard(
    [
        Paragraph("Delayed 15+ min", card_label),
        Paragraph(kpi_data["delay_rate"], card_value),
        Paragraph("All carriers here", card_detail),
        Paragraph(kpi_data["delay_comparison"], card_tag_red),
    ],
    width=168,
    height=140
)

    arrivals_card = RoundedCard(
    [
        Paragraph("Arrivals compared", card_label),
        Paragraph(kpi_data["total_flights"], card_value),
        Paragraph(f'{kpi_data["carrier_count"]} carriers', card_detail),
        Paragraph(f'Over the floor of {kpi_data["flight_floor"]:,}', card_detail),
    ],
    width=168,
    height=140
)
    kpi_table = Table(
    [[best_card, worst_card, delay_card, arrivals_card]],
    colWidths=[180, 180, 180, 180],
    style=TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ])
)
    elements.append(Spacer(1, 25))
    elements.append(kpi_table)
    
    elements.append(AirlineChart(summary))

# Start Page 2
    elements.append(PageBreak())

# First: Why flights are delayed
    elements.append(DelayCausesChart(shares))
    elements.append(Spacer(1, 10))
# Second: Delays over time
    chart = Image(delays_over_time_png(summary), width=500, height=220)
    elements.append(chart)
    

    elements.append(PageBreak())
     
    heatmap_title = ParagraphStyle(
    "HeatmapTitle",
    fontName="Helvetica-Bold",
    fontSize=15,
    textColor=colors.black,
    alignment=1
)
    elements.append(Paragraph(
    "WEATHER-RELATED DELAYS · MONTHLY OVERVIEW",
    heatmap_title
))

    elements.append(Spacer(1, 8))

    heatmap = Image(weather_heatmap_png(), width=500, height=220)

    elements.append(heatmap)
    table_data = [
    ["Airline", "Flights", "Delay Rate", "Avg Delay", "Cancel Rate"]
]
    elements.append(Spacer(1, 15))

    table_title = ParagraphStyle(
    "TableTitle",
    fontName="Helvetica-Bold",
    fontSize=20,
    leading=23,
    textColor=colors.black,
    alignment=0
)
    elements.append(Paragraph(
    "Every Carrier, Ranked",
    table_title
))

    elements.append(Spacer(1, 10))
    for _, row in summary.iterrows():
      table_data.append([
        Paragraph(row["carrier_label"], styles["Normal"]),
        f'{row["flights"]:,}',
        f'{row["delay_rate"]:.1%}',
        f'{row["avg_delay"]:.0f} min',
        f'{row["cancel_rate"]:.2%}'
    ])

     
    airline_table = Table(table_data, colWidths=[300, 75, 85, 85, 85])
    elements.append(airline_table)
    airline_table.setStyle(
    TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ])
)
    elements.append(Spacer(1, 15))

   
    # Add more content to the PDF as needed
    doc.build(elements)
    pdf = buffer.getvalue()
    buffer.close()
   
    return pdf      
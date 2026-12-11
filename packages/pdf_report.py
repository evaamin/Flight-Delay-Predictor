from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter,landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph,Table, TableStyle,Spacer,Flowable, PageBreak,Image
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from streamlit import elements

from packages.plot_data import yearly_airline_delays,month_delay_heatmap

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
    fig = yearly_airline_delays(summary)

    fig.update_layout(
    title=dict(
        text="<b>DELAYS OVER TIME · TOP 5 HERE</b>",
        x=0.5,
        xanchor="center",
        y=0.95,
        font=dict(size=25, color="#111111")
    ),
    showlegend=True,
    legend=dict(
        orientation="h",
        x=0.5,
        xanchor="center",
        y=1.08,
        yanchor="bottom",
        font=dict(size=10)
    ),
    height=330,
    margin=dict(l=45, r=20, t=100, b=35)
)

    chart_image = fig.to_image(format="png")
    chart = Image(BytesIO(chart_image), width=500, height=220)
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

    fig = month_delay_heatmap()

    chart_image = fig.to_image(format="png")

    heatmap = Image(BytesIO(chart_image), width=500, height=220)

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
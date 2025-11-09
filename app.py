import streamlit as st
import pdfplumber
from PIL import Image
from streamlit_drawable_canvas import st_canvas
import io
import json
import os
import pandas as pd
from parser import parse_with_template

st.set_page_config(layout="wide")
st.title("PDF Data Extractor")

# Main Navigation
app_mode = st.sidebar.radio("Choose the app mode",
    ["Template Builder", "Run Parser"])

if app_mode == "Template Builder":
    st.header("Template Maker")

    # Initialize session state for annotations if not already present
    if 'annotations' not in st.session_state:
        st.session_state.annotations = []

    uploaded_file = st.file_uploader("Upload a sample PDF", type=["pdf"], key="template_pdf_uploader")
    template_name = st.text_input("Template Name", "chase_statement")

    # New UI elements for labeling
    field_type = st.radio("Field Type", ('Single Field', 'Table Column'))
    field_label = st.text_input("Field Label")

    if uploaded_file is not None:
        with pdfplumber.open(uploaded_file) as pdf:
            page_numbers = list(range(1, len(pdf.pages) + 1))
            selected_page_number = st.number_input(
                "Select Page Number",
                min_value=1,
                max_value=len(pdf.pages),
                value=1,
                step=1
            )
            
            page_scope = st.radio("Apply to", ('Page 1', 'Transaction Pages'))

            page = pdf.pages[selected_page_number - 1]
            
            # Get original PDF page dimensions
            pdf_width = page.width
            pdf_height = page.height

            # Convert PDF page to image
            page_image = page.to_image(resolution=150)
            img_byte_arr = io.BytesIO()
            page_image.original.save(img_byte_arr, format="PNG")
            img_byte_arr = img_byte_arr.getvalue()

            # Get image dimensions
            image_width = page_image.original.width
            image_height = page_image.original.height

            st.image(img_byte_arr, caption=f"Page {selected_page_number} of PDF", use_column_width=True)

            # Create a canvas for drawing rectangles
            canvas_result = st_canvas(
                fill_color="rgba(255, 165, 0, 0.3)",  # Fixed fill color with some opacity
                stroke_width=2,
                stroke_color="rgba(255, 0, 0, 1)",
                background_image=Image.open(io.BytesIO(img_byte_arr)),
                update_streamlit=True,
                height=image_height,
                width=image_width,
                drawing_mode="rect",
                key="canvas",
            )

            # Scaling function
            def scale_coords(canvas_coords, pdf_w, pdf_h, img_w, img_h):
                scale_x = pdf_w / img_w
                scale_y = pdf_h / img_h
                scaled_left = canvas_coords['left'] * scale_x
                scaled_top = canvas_coords['top'] * scale_y
                scaled_width = canvas_coords['width'] * scale_x
                scaled_height = canvas_coords['height'] * scale_y
                return {
                    'left': scaled_left,
                    'top': scaled_top,
                    'width': scaled_width,
                    'height': scaled_height
                }

            # Logic to store annotations
            if canvas_result.json_data is not None:
                objects = canvas_result.json_data['objects']
                if objects:
                    # Only consider the last drawn object for annotation
                    last_object = objects[-1]
                    canvas_coords = {
                        'left': last_object['left'],
                        'top': last_object['top'],
                        'width': last_object['width'],
                        'height': last_object['height']
                    }
                    
                    # Scale coordinates back to PDF points
                    scaled_coords = scale_coords(canvas_coords, pdf_width, pdf_height, image_width, image_height)

                    annotation = {
                        'label': field_label,
                        'type': field_type.replace(' ', '_').lower(), # Convert 'Single Field' to 'single_field'
                        'page': selected_page_number,
                        'page_scope': page_scope.replace(' ', '_').lower(), # 'page_1' or 'transaction_pages'
                        'coords': scaled_coords
                    }
                    # Avoid adding duplicate annotations if the last one is the same
                    if not st.session_state.annotations or st.session_state.annotations[-1] != annotation:
                        st.session_state.annotations.append(annotation)

            st.write("Current Annotations:", st.session_state.annotations)

            # Save Template Button
            if st.button("Save Template"):
                if template_name:
                    file_name = f"{template_name}.json"
                    
                    page_1_annotations = [a for a in st.session_state.annotations if a['page_scope'] == 'page_1']
                    transaction_page_annotations = [a for a in st.session_state.annotations if a['page_scope'] == 'transaction_pages']

                    template_data = {
                        "template_name": template_name,
                        "page_1_annotations": page_1_annotations,
                        "transaction_page_annotations": transaction_page_annotations
                    }
                    with open(file_name, "w") as f:
                        json.dump(template_data, f, indent=4)
                    st.success(f"Template '{template_name}' saved as {file_name}")
                else:
                    st.warning("Please enter a Template Name before saving.")

elif app_mode == "Run Parser":
    st.header("Run Parser")

    uploaded_pdfs = st.file_uploader("Upload PDFs for Data Extraction", type=["pdf"], accept_multiple_files=True, key="data_pdf_uploader")

    # Get list of available templates
    template_files = [f for f in os.listdir(".") if f.endswith(".json")]
    selected_template = st.selectbox("Select a Template", template_files)

    if st.button("Run Parser"):
        if uploaded_pdfs and selected_template:
            all_extracted_data = []
            for pdf_file in uploaded_pdfs:
                # Save uploaded PDF temporarily
                with open(f"temp_{pdf_file.name}", "wb") as f:
                    f.write(pdf_file.getbuffer())
                
                extracted_data = parse_with_template(f"temp_{pdf_file.name}", selected_template)
                all_extracted_data.append(extracted_data)
                
                # Clean up temporary PDF file
                os.remove(f"temp_{pdf_file.name}")

            if all_extracted_data:
                # Assuming all templates extract the same fields, we can create a DataFrame
                # This part might need refinement based on how diverse the extracted data can be
                df = pd.DataFrame(all_extracted_data)
                st.dataframe(df)

                # Download as CSV
                csv_data = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="Download Data as CSV",
                    data=csv_data,
                    file_name="extracted_data.csv",
                    mime="text/csv",
                )

                # Download as JSON
                json_data = json.dumps(all_extracted_data, indent=4).encode('utf-8')
                st.download_button(
                    label="Download Data as JSON",
                    data=json_data,
                    file_name="extracted_data.json",
                    mime="application/json",
                )
            else:
                st.warning("No data extracted.")
        else:
            st.warning("Please upload PDFs and select a template.")
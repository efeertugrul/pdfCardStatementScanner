import pdfplumber
import json

def parse_with_template(pdf_file_path, template_json_path):
    with open(template_json_path, 'r') as f:
        template = json.load(f)

    extracted_data = {}
    all_transactions = []

    with pdfplumber.open(pdf_file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_number = i + 1
            
            annotations_to_apply = []
            if page_number == 1:
                annotations_to_apply = template.get('page_1_annotations', [])
            else:
                annotations_to_apply = template.get('transaction_page_annotations', [])

            page_extracted_data = {}
            current_page_transactions = []

            # Collect all words with their bounding boxes for table column processing
            page_words = page.extract_words()

            for annotation in annotations_to_apply:
                label = annotation['label']
                field_type = annotation['type']
                coords = annotation['coords']

                # Extract text based on coordinates
                cropped_text = page.crop((coords['left'], coords['top'], coords['left'] + coords['width'], coords['top'] + coords['height']))

                if field_type == 'single_field':
                    page_extracted_data[label] = cropped_text.extract_text().strip()
                elif field_type == 'table_column':
                    # For table columns, we need to extract words and group them by y-coordinate
                    column_words = []
                    for word in page_words:
                        word_bbox = (word['x0'], word['top'], word['x1'], word['bottom'])
                        # Check if word is within the column's bounding box
                        if (word['x0'] >= coords['left'] and word['x1'] <= coords['left'] + coords['width'] and
                            word['top'] >= coords['top'] and word['bottom'] <= coords['top'] + coords['height']):
                            column_words.append({'text': word['text'], 'y': word['y0']})
                    
                    # Group words by y-coordinate to form rows
                    # A small tolerance for y-coordinate to group words on the same line
                    y_tolerance = 3 # pixels
                    
                    grouped_words = {}
                    for word in column_words:
                        found_group = False
                        for y_coord in grouped_words.keys():
                            if abs(word['y'] - y_coord) <= y_tolerance:
                                grouped_words[y_coord].append(word['text'])
                                found_group = True
                                break
                        if not found_group:
                            grouped_words[word['y']] = [word['text']]
                    
                    # Sort by y-coordinate and join words in each row
                    sorted_y_coords = sorted(grouped_words.keys())
                    column_data = [" ".join(grouped_words[y]) for y in sorted_y_coords]
                    
                    # Store column data temporarily, will be combined later
                    # This assumes that all table columns for a transaction are on the same page
                    # and will be processed together to form rows.
                    # For now, we'll just store them as a list per column.
                    page_extracted_data[label] = column_data
            
            if page_number == 1:
                extracted_data.update(page_extracted_data)
            else:
                # For transaction pages, we need to combine the column data into rows
                # This part needs to be more sophisticated to handle multiple columns
                # and align them correctly into rows.
                # For now, we'll just append the column data as is.
                # This will be refined in the next step.
                all_transactions.append(page_extracted_data)

    # After processing all pages, combine transaction data into rows
    # This is a placeholder and needs proper implementation for row alignment
    # based on y-coordinates across different columns.
    combined_transactions = []
    if all_transactions:
        # Assuming all transaction pages have the same set of table columns
        # and we need to align them by row.
        # This is a simplified approach and might need more robust logic
        # if y-coordinates don't perfectly align across columns.
        
        # Get all unique labels from transaction pages
        transaction_labels = set()
        for page_data in all_transactions:
            for label, data in page_data.items():
                if isinstance(data, list): # Only consider table columns
                    transaction_labels.add(label)
        
        # Create a dictionary to hold all column data, indexed by approximate y-coordinate
        # This will help in aligning data across different columns
        aligned_data_by_y = {}

        for page_data in all_transactions:
            for label, data_list in page_data.items():
                if isinstance(data_list, list):
                    # For each item in the column data, we need its original y-coordinate
                    # This requires modifying the column_words collection to include y-coords
                    # For now, we'll use a simplified approach assuming order is maintained.
                    for idx, item in enumerate(data_list):
                        # Use a placeholder for y-coordinate for now, will be replaced with actual y-coord
                        # when we modify column_words to store y-coords with extracted text.
                        approx_y = f"page_{page_number}_row_{idx}" # This is a temporary key
                        if approx_y not in aligned_data_by_y:
                            aligned_data_by_y[approx_y] = {}
                        aligned_data_by_y[approx_y][label] = item
        
        # Convert aligned_data_by_y into a list of dictionaries (rows)
        for y_key in sorted(aligned_data_by_y.keys()):
            combined_transactions.append(aligned_data_by_y[y_key])

    extracted_data['transactions'] = combined_transactions

    return extracted_data
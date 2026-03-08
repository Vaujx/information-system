"""
Excel Template and Import/Export Handler
Handles custom Excel template creation, import, and bulk export
"""

import os
import json
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime
from database import execute_query, execute_update, execute_insert

class ExcelHandler:
    """Handle Excel template and export operations"""
    
    def __init__(self, excel_templates_folder):
        self.excel_templates_folder = excel_templates_folder
        self.thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        self.header_fill = PatternFill(start_color="0066CC", end_color="0066CC", fill_type="solid")
        self.header_font = Font(bold=True, color="FFFFFF")
        
    def create_custom_template(self, template_name, fields):
        """
        Create a custom Excel template with specified fields
        
        Args:
            template_name: Name of the template
            fields: List of field dictionaries with 'name' and 'type'
        
        Returns:
            dict with success status and template file path
        """
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Template"
            
            # Add header row
            for col_num, field in enumerate(fields, 1):
                cell = ws.cell(row=1, column=col_num)
                cell.value = field['name']
                cell.fill = self.header_fill
                cell.font = self.header_font
                cell.alignment = Alignment(horizontal='center', vertical='center')
                cell.border = self.thin_border
            
            # Set column widths
            for col_num in range(1, len(fields) + 1):
                ws.column_dimensions[get_column_letter(col_num)].width = 20
            
            # Add a few empty rows for data entry
            for row_num in range(2, 22):
                for col_num in range(1, len(fields) + 1):
                    cell = ws.cell(row=row_num, column=col_num)
                    cell.border = self.thin_border
                    cell.alignment = Alignment(horizontal='left', vertical='center')
            
            # Save template
            filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{template_name}.xlsx"
            filepath = os.path.join(self.excel_templates_folder, filename)
            wb.save(filepath)
            
            return {
                'success': True,
                'filename': filename,
                'filepath': filepath,
                'message': f'Template "{template_name}" created successfully'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def create_pds_excel(self, officer_id, officer_name):
        """
        Create a professional Excel file with PDS fields for an officer
        
        Args:
            officer_id: ID of the officer
            officer_name: Full name of the officer
        
        Returns:
            dict with success status and file path
        """
        try:
            # Get officer and PDS data
            officer = execute_query(
                "SELECT * FROM officers WHERE id = %s",
                (officer_id,)
            )
            pds_result = execute_query(
                "SELECT * FROM officer_pds WHERE officer_id = %s",
                (officer_id,)
            )
            
            wb = Workbook()
            ws = wb.active
            ws.title = "Personal Data Sheet"
            
            # Add title header
            ws.merge_cells('A1:D1')
            title_cell = ws['A1']
            title_cell.value = "PERSONAL DATA SHEET (CS FORM 212)"
            title_cell.font = Font(bold=True, size=14, color="FFFFFF")
            title_cell.fill = PatternFill(start_color="003366", end_color="003366", fill_type="solid")
            title_cell.alignment = Alignment(horizontal='center', vertical='center')
            ws.row_dimensions[1].height = 25
            
            # Add officer info header
            ws.merge_cells('A2:D2')
            officer_header = ws['A2']
            officer_header.value = f"Officer: {officer_name}"
            officer_header.font = Font(bold=True, size=11)
            officer_header.fill = PatternFill(start_color="0099CC", end_color="0099CC", fill_type="solid")
            officer_header.font = Font(bold=True, color="FFFFFF")
            ws.row_dimensions[2].height = 20
            
            # Add details
            row = 4
            pds_data = pds_result[0] if pds_result else {}
            
            sections = [
                ("PERSONAL INFORMATION", self._get_personal_info(pds_data)),
                ("FAMILY BACKGROUND", self._get_family_info(pds_data)),
                ("EDUCATIONAL BACKGROUND", self._get_education_info(pds_data)),
                ("WORK EXPERIENCE", self._get_work_info(pds_data))
            ]
            
            for section_title, section_data in sections:
                # Add section header
                ws.merge_cells(f'A{row}:D{row}')
                section_cell = ws[f'A{row}']
                section_cell.value = section_title
                section_cell.font = Font(bold=True, color="FFFFFF", size=11)
                section_cell.fill = PatternFill(start_color="0066CC", end_color="0066CC", fill_type="solid")
                section_cell.alignment = Alignment(horizontal='left', vertical='center')
                ws.row_dimensions[row].height = 18
                row += 1
                
                # Add field boxes
                for label, value in section_data:
                    ws[f'A{row}'].value = label
                    ws[f'A{row}'].font = Font(bold=True, size=10)
                    ws[f'A{row}'].fill = PatternFill(start_color="E8F1F8", end_color="E8F1F8", fill_type="solid")
                    ws[f'A{row}'].border = self.thin_border
                    
                    ws.merge_cells(f'B{row}:D{row}')
                    ws[f'B{row}'].value = value or ''
                    ws[f'B{row}'].border = self.thin_border
                    ws[f'B{row}'].alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
                    
                    ws.row_dimensions[row].height = 20
                    row += 1
                
                row += 1  # Add spacing between sections
            
            # Set column widths
            ws.column_dimensions['A'].width = 30
            ws.column_dimensions['B'].width = 35
            ws.column_dimensions['C'].width = 20
            ws.column_dimensions['D'].width = 20
            
            # Save file
            filename = f"PDS_{officer_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            filepath = os.path.join(self.excel_templates_folder, filename)
            wb.save(filepath)
            
            return {
                'success': True,
                'filename': filename,
                'filepath': filepath
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _get_personal_info(self, pds_data):
        """Extract personal information from PDS data"""
        personal_dict = json.loads(pds_data.get('personal_info', '{}')) if isinstance(pds_data.get('personal_info'), str) else pds_data.get('personal_info', {})
        return [
            ('Surname', personal_dict.get('surname', '')),
            ('First Name', personal_dict.get('first_name', '')),
            ('Middle Name', personal_dict.get('middle_name', '')),
            ('Date of Birth', personal_dict.get('date_of_birth', '')),
            ('Civil Status', personal_dict.get('civil_status', '')),
            ('Citizenship', personal_dict.get('citizenship', '')),
        ]
    
    def _get_family_info(self, pds_data):
        """Extract family information from PDS data"""
        family_dict = json.loads(pds_data.get('family_info', '{}')) if isinstance(pds_data.get('family_info'), str) else pds_data.get('family_info', {})
        return [
            ('Spouse Name', family_dict.get('spouse_name', '')),
            ('Father Name', family_dict.get('father_name', '')),
            ('Mother Name', family_dict.get('mother_name', '')),
        ]
    
    def _get_education_info(self, pds_data):
        """Extract education information from PDS data"""
        edu_dict = json.loads(pds_data.get('education', '{}')) if isinstance(pds_data.get('education'), str) else pds_data.get('education', {})
        return [
            ('Elementary School', edu_dict.get('elementary_school', '')),
            ('High School', edu_dict.get('high_school', '')),
            ('College/University', edu_dict.get('college_name', '')),
            ('College Course', edu_dict.get('college_course', '')),
        ]
    
    def _get_work_info(self, pds_data):
        """Extract work information from PDS data"""
        work_dict = json.loads(pds_data.get('work_experience', '{}')) if isinstance(pds_data.get('work_experience'), str) else pds_data.get('work_experience', {})
        return [
            ('Current Position', work_dict.get('current_position', '')),
            ('Department', work_dict.get('department', '')),
            ('Years in Service', work_dict.get('years_in_service', '')),
        ]
    
    def _add_pds_personal_sheet(self, ws, pds_data):
        """Add personal information to PDS sheet"""
        pds_dict = json.loads(pds_data.get('personal_info', '{}')) if isinstance(pds_data.get('personal_info'), str) else pds_data.get('personal_info', {})
        
        rows = [
            ('Surname', pds_dict.get('surname', '')),
            ('First Name', pds_dict.get('first_name', '')),
            ('Middle Name', pds_dict.get('middle_name', '')),
            ('Name Extension', pds_dict.get('name_extension', '')),
            ('Date of Birth', pds_dict.get('date_of_birth', '')),
            ('Place of Birth', pds_dict.get('place_of_birth', '')),
            ('Sex', pds_dict.get('sex_at_birth', '')),
            ('Height (m)', pds_dict.get('height', '')),
            ('Weight (kg)', pds_dict.get('weight', '')),
            ('Blood Type', pds_dict.get('blood_type', '')),
            ('Civil Status', pds_dict.get('civil_status', '')),
            ('Citizenship', pds_dict.get('citizenship', '')),
            ('Residential Address', pds_dict.get('residential_address', '')),
            ('Permanent Address', pds_dict.get('permanent_address', '')),
            ('Telephone', pds_dict.get('telephone_no', '')),
            ('Mobile', pds_dict.get('mobile_no', '')),
            ('Email', pds_dict.get('email_address', '')),
        ]
        
        for row_num, (label, value) in enumerate(rows, 1):
            ws.cell(row=row_num, column=1).value = label
            ws.cell(row=row_num, column=1).font = Font(bold=True)
            ws.cell(row=row_num, column=2).value = value
        
        ws.column_dimensions['A'].width = 25
        ws.column_dimensions['B'].width = 40
    
    def _add_pds_family_sheet(self, ws, pds_data):
        """Add family information to PDS sheet"""
        family_dict = json.loads(pds_data.get('family_info', '{}')) if isinstance(pds_data.get('family_info'), str) else pds_data.get('family_info', {})
        
        rows = [
            ('Spouse Name', family_dict.get('spouse_name', '')),
            ('Spouse Date of Birth', family_dict.get('spouse_dob', '')),
            ('Children Count', family_dict.get('children_count', '')),
            ('Father Name', family_dict.get('father_name', '')),
            ('Mother Name', family_dict.get('mother_name', '')),
        ]
        
        for row_num, (label, value) in enumerate(rows, 1):
            ws.cell(row=row_num, column=1).value = label
            ws.cell(row=row_num, column=1).font = Font(bold=True)
            ws.cell(row=row_num, column=2).value = value
        
        ws.column_dimensions['A'].width = 25
        ws.column_dimensions['B'].width = 40
    
    def _add_pds_education_sheet(self, ws, pds_data):
        """Add education information to PDS sheet"""
        edu_dict = json.loads(pds_data.get('education', '{}')) if isinstance(pds_data.get('education'), str) else pds_data.get('education', {})
        
        rows = [
            ('Elementary School', edu_dict.get('elementary_school', '')),
            ('Elementary Year Graduated', edu_dict.get('elementary_year', '')),
            ('High School', edu_dict.get('high_school', '')),
            ('High School Year Graduated', edu_dict.get('high_school_year', '')),
            ('Vocational School', edu_dict.get('vocational_school', '')),
            ('Vocational Year Graduated', edu_dict.get('vocational_year', '')),
            ('College/University', edu_dict.get('college_name', '')),
            ('College Course', edu_dict.get('college_course', '')),
            ('College Year Graduated', edu_dict.get('college_year', '')),
            ('Graduate School', edu_dict.get('graduate_school', '')),
            ('Graduate Program', edu_dict.get('graduate_program', '')),
            ('Graduate Year Graduated', edu_dict.get('graduate_year', '')),
        ]
        
        for row_num, (label, value) in enumerate(rows, 1):
            ws.cell(row=row_num, column=1).value = label
            ws.cell(row=row_num, column=1).font = Font(bold=True)
            ws.cell(row=row_num, column=2).value = value
        
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 40
    
    def _add_pds_work_sheet(self, ws, pds_data):
        """Add work experience information to PDS sheet"""
        work_dict = json.loads(pds_data.get('work_experience', '{}')) if isinstance(pds_data.get('work_experience'), str) else pds_data.get('work_experience', {})
        
        rows = [
            ('Current Position', work_dict.get('current_position', '')),
            ('Years in Service', work_dict.get('years_in_service', '')),
            ('Department', work_dict.get('department', '')),
            ('Salary Grade', work_dict.get('salary_grade', '')),
            ('Special Skills', work_dict.get('special_skills', '')),
            ('Awards/Recognition', work_dict.get('awards', '')),
        ]
        
        for row_num, (label, value) in enumerate(rows, 1):
            ws.cell(row=row_num, column=1).value = label
            ws.cell(row=row_num, column=1).font = Font(bold=True)
            ws.cell(row=row_num, column=2).value = value
        
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 40
    
    def create_bulk_export(self, officer_ids, export_type='pds'):
        """
        Create a bulk export Excel file with multiple officers
        Each officer gets their own sheet with tabs
        
        Args:
            officer_ids: List of officer IDs to export
            export_type: 'pds', 'saln', or 'combined'
        
        Returns:
            dict with success status and file path
        """
        try:
            wb = Workbook()
            wb.remove(wb.active)  # Remove default sheet
            
            for officer_id in officer_ids:
                # Get officer info
                officer = execute_query(
                    "SELECT id, first_name, last_name FROM officers WHERE id = %s",
                    (officer_id,)
                )
                
                if not officer:
                    continue
                
                officer_name = f"{officer[0]['first_name']} {officer[0]['last_name']}"
                sheet_name = officer_name[:31]  # Excel sheet names max 31 chars
                
                if export_type in ['pds', 'combined']:
                    # Get PDS data
                    pds = execute_query(
                        "SELECT * FROM officer_pds WHERE officer_id = %s",
                        (officer_id,)
                    )
                    if pds:
                        ws_pds = wb.create_sheet(f"{sheet_name}")
                        self._add_pds_personal_sheet(ws_pds, pds[0])
                
                if export_type in ['saln', 'combined']:
                    # Get SALN data
                    saln = execute_query(
                        "SELECT * FROM officer_saln WHERE officer_id = %s",
                        (officer_id,)
                    )
                    if saln:
                        ws_saln = wb.create_sheet(f"{sheet_name} - SALN")
                        self._add_saln_sheet(ws_saln, saln[0])
            
            # Save bulk export
            filename = f"Bulk_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            filepath = os.path.join(self.excel_templates_folder, filename)
            wb.save(filepath)
            
            return {
                'success': True,
                'filename': filename,
                'filepath': filepath
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _add_saln_sheet(self, ws, saln_data):
        """Add SALN data to sheet"""
        saln_dict = json.loads(saln_data.get('saln_data', '{}')) if isinstance(saln_data.get('saln_data'), str) else saln_data.get('saln_data', {})
        
        rows = [
            ('Real Property', saln_dict.get('real_property', '')),
            ('Personal Property', saln_dict.get('personal_property', '')),
            ('Bank Deposits', saln_dict.get('bank_deposits', '')),
            ('Vehicles', saln_dict.get('vehicles', '')),
            ('Jewelry/Valuables', saln_dict.get('jewelry', '')),
            ('Total Assets', saln_dict.get('total_assets', '')),
            ('Mortgages', saln_dict.get('mortgages', '')),
            ('Bank Loans', saln_dict.get('bank_loans', '')),
            ('Credit Cards', saln_dict.get('credit_cards', '')),
            ('Other Liabilities', saln_dict.get('other_liabilities', '')),
            ('Total Liabilities', saln_dict.get('total_liabilities', '')),
            ('Net Worth', saln_dict.get('net_worth', '')),
        ]
        
        for row_num, (label, value) in enumerate(rows, 1):
            ws.cell(row=row_num, column=1).value = label
            ws.cell(row=row_num, column=1).font = Font(bold=True)
            ws.cell(row=row_num, column=2).value = value
        
        ws.column_dimensions['A'].width = 25
        ws.column_dimensions['B'].width = 40
    
    def import_pds_from_excel(self, filepath, officer_id):
        """
        Import PDS data from Excel file
        
        Args:
            filepath: Path to Excel file
            officer_id: Officer ID to import data for
        
        Returns:
            dict with success status
        """
        try:
            wb = load_workbook(filepath)
            ws = wb.active
            
            # Extract data from sheet
            pds_data = {
                'personal_info': {},
                'family_info': {},
                'education': {},
                'work_experience': {}
            }
            
            # Parse rows (simplified - expects key:value format)
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
                label = row[0].value
                value = row[1].value if len(row) > 1 else None
                
                if not label:
                    continue
                
                # Categorize based on label
                label_lower = str(label).lower()
                if any(x in label_lower for x in ['surname', 'first', 'middle', 'date of birth', 'blood', 'height', 'weight', 'civil', 'citizenship', 'address', 'phone', 'email']):
                    pds_data['personal_info'][label] = value
                elif any(x in label_lower for x in ['spouse', 'children', 'father', 'mother']):
                    pds_data['family_info'][label] = value
                elif any(x in label_lower for x in ['school', 'college', 'university', 'graduate']):
                    pds_data['education'][label] = value
                elif any(x in label_lower for x in ['position', 'years', 'department', 'salary', 'skills', 'award']):
                    pds_data['work_experience'][label] = value
            
            # Save to database
            existing = execute_query(
                "SELECT id FROM officer_pds WHERE officer_id = %s",
                (officer_id,)
            )
            
            if existing:
                execute_update(
                    "UPDATE officer_pds SET personal_info=%s, family_info=%s, education=%s, work_experience=%s WHERE officer_id=%s",
                    (
                        json.dumps(pds_data['personal_info']),
                        json.dumps(pds_data['family_info']),
                        json.dumps(pds_data['education']),
                        json.dumps(pds_data['work_experience']),
                        officer_id
                    )
                )
            else:
                execute_insert(
                    "INSERT INTO officer_pds (officer_id, personal_info, family_info, education, work_experience) VALUES (%s, %s, %s, %s, %s)",
                    (
                        officer_id,
                        json.dumps(pds_data['personal_info']),
                        json.dumps(pds_data['family_info']),
                        json.dumps(pds_data['education']),
                        json.dumps(pds_data['work_experience'])
                    )
                )
            
            return {
                'success': True,
                'message': 'PDS imported successfully'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

# Initialize handler
excel_handler = None

def init_excel_handler(excel_templates_folder):
    """Initialize the Excel handler"""
    global excel_handler
    excel_handler = ExcelHandler(excel_templates_folder)
    return excel_handler

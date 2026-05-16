import customtkinter as ctk
import cv2
from PIL import Image
import google.generativeai as genai
import threading
import ctypes
import io

# Force Windows to use absolute pixel scaling for crisp UI
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except:
    pass

# --- 1. SETUP ---
API_KEY = "API KEY" 
genai.configure(api_key=API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

# Industrial Dark Mode
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")

class AgritechQAApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Supply Chain QA System")
        self.attributes('-fullscreen', True)
        self.bind("<Escape>", lambda e: self.destroy())

        # STATE VARIABLES
        self.scan_state = 0
        self.frames_captured = []
        self.angles = ["TOP", "BOTTOM", "SIDE A", "SIDE B"]
        self.is_scanning = True 
        self.cam_w, self.cam_h = 800, 600
        
        # --- FACILITY CLIMATE STATE ---
        self.facility_temp = 10 # Default to 10°C

        # ==========================================
        # UI: PHASE 1 - THE SCANNER (Industrial)
        # ==========================================
        self.scanner_container = ctk.CTkFrame(self, fg_color="#0a0a0a")
        self.scanner_container.place(relx=0, rely=0, relwidth=1, relheight=1)
        
        # Left Panel - Control Board
        self.sidebar = ctk.CTkFrame(self.scanner_container, width=450, corner_radius=0, fg_color="#171717", border_width=1, border_color="#333333")
        self.sidebar.place(relx=0, rely=0, relheight=1)
        
        self.logo = ctk.CTkLabel(self.sidebar, text="AGRI-QA v1.5", font=("Consolas", 36, "bold"), text_color="#00ff00")
        self.logo.pack(pady=(50, 10))
        
        self.status_badge = ctk.CTkLabel(self.sidebar, text="[ SYSTEM ONLINE ]", text_color="#00ff00", font=("Consolas", 16))
        self.status_badge.pack(pady=(0, 30))

        self.scan_progress = ctk.CTkProgressBar(self.sidebar, width=350, progress_color="#00ff00", fg_color="#333333")
        self.scan_progress.pack(pady=(0, 40))
        self.scan_progress.set(0)

        self.instruction_text = ctk.CTkLabel(self.sidebar, text="COMMODITY SCAN PROTOCOL:\n\n1. Center commodity in feed.\n2. Execute capture sequence.\n3. Rotate 90 degrees.", 
                                             font=("Consolas", 16), text_color="#a3a3a3", justify="left")
        self.instruction_text.pack(padx=30, pady=20)

        # --- FACILITY CLIMATE SLIDER UI ---
        self.climate_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.climate_frame.pack(pady=(20, 20), fill="x", padx=30)
        
        self.climate_label = ctk.CTkLabel(self.climate_frame, text="FACILITY TEMP: 10°C", font=("Consolas", 14, "bold"), text_color="#00aaff")
        self.climate_label.pack(anchor="w", pady=(0, 5))
        
        self.climate_slider = ctk.CTkSlider(self.climate_frame, from_=0, to=20, number_of_steps=20, 
                                         button_color="#00aaff", button_hover_color="#0077cc", progress_color="#00aaff",
                                         command=self.update_climate)
        self.climate_slider.set(10)
        self.climate_slider.pack(fill="x")

        self.scan_btn = ctk.CTkButton(self.sidebar, text="INITIATE CAPTURE [1/4]", height=70, corner_radius=5,
                                      fg_color="#005500", hover_color="#008800", text_color="white",
                                      font=("Consolas", 18, "bold"),
                                      command=self.advance_scan)
        self.scan_btn.pack(side="bottom", pady=50, padx=30, fill="x")

        self.exit_btn = ctk.CTkButton(self.sidebar, text="SHUTDOWN SYSTEM", height=40, corner_radius=5,
                                      fg_color="#550000", hover_color="#880000", font=("Consolas", 14), command=self.destroy)
        self.exit_btn.pack(side="bottom", pady=0, padx=30, fill="x")

        # Right Panel - Camera Feed
        self.main_view = ctk.CTkFrame(self.scanner_container, corner_radius=0, fg_color="#000000")
        self.main_view.place(relx=0.35, rely=0, relwidth=0.65, relheight=1)
        
        self.cam_display = ctk.CTkLabel(self.main_view, text="INITIALIZING OPTICS...", text_color="#00ff00", font=("Consolas", 24))
        self.cam_display.pack(expand=True, fill="both")

        # ==========================================
        # UI: PHASE 1.5 - DATA PROCESSING
        # ==========================================
        self.loading_container = ctk.CTkFrame(self, fg_color="#0a0a0a")
        self.loading_text = ctk.CTkLabel(self.loading_container, text="> COMPRESSING TELEMETRY...\n> CONSULTING NEURAL NET...\n> LOCKING CLIMATE MATRIX...", 
                                         font=("Consolas", 28), text_color="#00ff00", justify="left")
        self.loading_text.place(relx=0.5, rely=0.5, anchor="center")

        # ==========================================
        # UI: PHASE 2 - THE LOGISTICS REPORT
        # ==========================================
        self.result_container = ctk.CTkFrame(self, fg_color="#0a0a0a") 
        
        self.result_card = ctk.CTkFrame(self.result_container, corner_radius=5, fg_color="#171717", border_width=2, border_color="#00ff00")
        self.result_card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.75, relheight=0.85)

        self.res_header = ctk.CTkLabel(self.result_card, text="COMMODITY ANALYSIS REPORT", font=("Consolas", 28, "bold"), text_color="#ffffff", bg_color="#005500")
        self.res_header.pack(fill="x", pady=(0, 30), ipady=15)

        self.data_frame = ctk.CTkFrame(self.result_card, fg_color="transparent")
        self.data_frame.pack(fill="both", expand=True, padx=50)

        # Dynamic references so we can update the text later
        self.lbl_title, self.val_title = self.create_data_row("COMMODITY ID:")
        self.lbl_condition, self.val_condition = self.create_data_row("QUALITY/CONDITION:")
        self.lbl_temp, self.val_temp = self.create_data_row("OPTIMAL STORAGE TEMP:")
        self.lbl_ambient, self.val_ambient = self.create_data_row("SHELF LIFE (AMBIENT/LIGHT):")
        self.lbl_facility, self.val_facility = self.create_data_row(f"SHELF LIFE ({self.facility_temp}°C):")
        self.lbl_action, self.val_action = self.create_data_row("RECOMMENDED ACTION:")

        self.reset_btn = ctk.CTkButton(self.result_card, text="NEW COMMODITY SCAN", height=60, corner_radius=5,
                                      fg_color="#005500", hover_color="#008800", text_color="#ffffff",
                                      font=("Consolas", 20, "bold"),
                                      command=self.reset_to_scanner)
        self.reset_btn.pack(side="bottom", pady=40, padx=50, fill="x")

        self.init_camera()

    def update_climate(self, value):
        self.facility_temp = int(value)
        self.climate_label.configure(text=f"FACILITY TEMP: {self.facility_temp}°C")

    def create_data_row(self, label_text):
        row = ctk.CTkFrame(self.data_frame, fg_color="transparent")
        row.pack(fill="x", pady=15)
        title_lbl = ctk.CTkLabel(row, text=label_text, font=("Consolas", 20, "bold"), text_color="#a3a3a3", width=350, anchor="w")
        title_lbl.pack(side="left")
        val_lbl = ctk.CTkLabel(row, text="...", font=("Consolas", 22), text_color="#00ff00", anchor="w", wraplength=600)
        val_lbl.pack(side="left", fill="x", expand=True)
        return title_lbl, val_lbl 

    def init_camera(self):
        self.is_scanning = True
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not self.cap.isOpened(): self.cap = cv2.VideoCapture(1, cv2.CAP_DSHOW)
        self.update_feed()

    def kill_camera(self):
        self.is_scanning = False
        if hasattr(self, 'cap') and self.cap.isOpened():
            self.cap.release()

    def update_feed(self):
        if not self.is_scanning: return 

        ret, frame = self.cap.read()
        if ret:
            frame = cv2.flip(frame, 1)
            frame = cv2.resize(frame, (self.cam_w, self.cam_h))
            
            # Industrial Crosshairs
            h, w, _ = frame.shape
            cv2.line(frame, (w//2, h//2 - 20), (w//2, h//2 + 20), (0, 255, 0), 2)
            cv2.line(frame, (w//2 - 20, h//2), (w//2 + 20, h//2), (0, 255, 0), 2)
            cv2.rectangle(frame, (w//2 - 200, h//2 - 200), (w//2 + 200, h//2 + 200), (0, 255, 0), 1)

            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.current_img = Image.fromarray(frame_rgb)
            
            # HIGHDPI FIX
            img_ctk = ctk.CTkImage(light_image=self.current_img, size=(self.cam_w, self.cam_h))
            self.cam_display.configure(image=img_ctk)
            self.cam_display.image = img_ctk 
        
        self.after(15, self.update_feed)

    def advance_scan(self):
        if not hasattr(self, 'current_img'): return

        if self.scan_state < 4:
            self.frames_captured.append(self.current_img.copy())
            self.scan_state += 1
            self.scan_progress.set(self.scan_state / 4.0)
            
            if self.scan_state < 4:
                next_angle = self.angles[self.scan_state]
                self.scan_btn.configure(text=f"CAPTURE {next_angle} [{self.scan_state + 1}/4]")
                self.status_badge.configure(text=f"[ ALIGN {next_angle} ]")
            else:
                self.kill_camera()
                self.scanner_container.place_forget() 
                self.loading_container.place(relx=0, rely=0, relwidth=1, relheight=1)
                threading.Thread(target=self.fetch_ai_analysis, daemon=True).start()

    def fetch_ai_analysis(self):
        # SUBTLE EASTER EGG PROMPT + PRIORITY FIX + CLIMATE INJECTION
        prompt = f"""
        You are an elite Agricultural Database and QA AI. 
        
        FIRST, verify the primary focus of the images:
        1. If an agricultural commodity (fruit/veg) is clearly visible, IGNORE any humans in the background and analyze the commodity.
        2. ONLY if NO commodity is present, and the main focus is a human male, output exactly: "EASTER EGG: HANDSOME GUY"
        3. ONLY if NO commodity is present, and the main focus is a human female, output exactly: "EASTER EGG: GORGEOUS WOMAN"
        4. If neither commodity nor human is present, output exactly: "ERROR: NO COMMODITY DETECTED".
        
        If an agricultural commodity IS detected, analyze it. You MUST provide exact estimations. 
        CRITICAL RULE: You are FORBIDDEN from outputting "Not specified", "N/A", or "Unknown". 
        
        The current storage facility is operating at EXACTLY {self.facility_temp}°C.
        
        Format your response EXACTLY like this:
        COMMODITY: [Name]
        CONDITION: [Assessment]
        TEMP: [Optimal Temp range °C]
        AMBIENT: [Number] Days
        FACILITY ({self.facility_temp}°C): [Number] Days
        ACTION: [Recommendation based on the {self.facility_temp}°C environment]
        """
        try:
            # FAST COMPRESSION
            optimized_frames = []
            for img in self.frames_captured:
                small_img = img.resize((512, 512), Image.Resampling.LANCZOS)
                img_byte_arr = io.BytesIO()
                small_img.save(img_byte_arr, format='JPEG', quality=75)
                img_byte_arr.seek(0)
                optimized_frames.append(Image.open(img_byte_arr))

            payload = [prompt] + optimized_frames
            
            # ZERO TEMPERATURE 
            response = model.generate_content(
                payload,
                generation_config=genai.types.GenerationConfig(temperature=0.0)
            )
            self.after(0, self.show_logistics_result, response.text)
        except Exception as e:
            print(f"Connection Error: {e}")
            self.after(0, self.handle_error)

    def handle_error(self):
        self.loading_container.place_forget()
        self.scanner_container.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.status_badge.configure(text="[ ERROR: CONNECTION FAILED ]", text_color="#ff0000")
        self.scan_btn.configure(state="normal", text="RETRY UPLOAD")
        self.init_camera() 

    def show_logistics_result(self, result_text):
        self.loading_container.place_forget() 

        # --- SUBTLE EASTER EGG 1: MALE ---
        if "HANDSOME GUY" in result_text.upper():
            self.val_title.configure(text="✨ HANDSOME GUY DETECTED ✨", text_color="#00aaff") # Cool blue
            self.val_condition.configure(text="Human subject. Please place a commodity in the frame.", text_color="#a3a3a3")
            self.val_temp.configure(text="--", text_color="#a3a3a3")
            self.val_ambient.configure(text="--", text_color="#a3a3a3")
            self.lbl_facility.configure(text=f"SHELF LIFE ({self.facility_temp}°C):")
            self.val_facility.configure(text="--", text_color="#a3a3a3")
            self.val_action.configure(text="SCAN ABORTED", text_color="#ffaa00")
            
            self.result_container.place(relx=0, rely=0, relwidth=1, relheight=1)
            return

        # --- SUBTLE EASTER EGG 2: FEMALE ---
        if "GORGEOUS WOMAN" in result_text.upper():
            self.val_title.configure(text="✨ GORGEOUS WOMAN DETECTED ✨", text_color="#fd79a8") # Soft pink
            self.val_condition.configure(text="Human subject. Please place a commodity in the frame.", text_color="#a3a3a3")
            self.val_temp.configure(text="--", text_color="#a3a3a3")
            self.val_ambient.configure(text="--", text_color="#a3a3a3")
            self.lbl_facility.configure(text=f"SHELF LIFE ({self.facility_temp}°C):")
            self.val_facility.configure(text="--", text_color="#a3a3a3")
            self.val_action.configure(text="SCAN ABORTED", text_color="#ffaa00")
            
            self.result_container.place(relx=0, rely=0, relwidth=1, relheight=1)
            return

        # --- THE ESCAPE HATCH ---
        if "ERROR: NO COMMODITY DETECTED" in result_text.upper():
            self.val_title.configure(text="NONE DETECTED", text_color="#ff0000")
            self.val_condition.configure(text="Target lost. Please place a valid agricultural item in the frame.", text_color="#ffaa00")
            self.val_temp.configure(text="--", text_color="#a3a3a3")
            self.val_ambient.configure(text="--", text_color="#a3a3a3")
            self.lbl_facility.configure(text=f"SHELF LIFE ({self.facility_temp}°C):")
            self.val_facility.configure(text="--", text_color="#a3a3a3")
            self.val_action.configure(text="SCAN ABORTED", text_color="#ff0000")
            
            self.result_container.place(relx=0, rely=0, relwidth=1, relheight=1)
            return 

        # --- NORMAL PARSING ---
        lines = [line.strip() for line in result_text.split('\n') if line.strip()]
        
        facility_key = f"FACILITY ({self.facility_temp}°C)"
        data = {
            "COMMODITY": "Unknown", "CONDITION": "N/A", 
            "TEMP": "N/A", "AMBIENT": "N/A", facility_key: "N/A", "ACTION": "N/A"
        }
        
        for line in lines:
            for key in data.keys():
                if line.startswith(f"{key}:"):
                    data[key] = line.split(f"{key}:")[1].strip()

        # Update Grid Text
        self.val_title.configure(text=data["COMMODITY"], text_color="#00ff00")
        self.val_condition.configure(text=data["CONDITION"], text_color="#00ff00")
        self.val_temp.configure(text=data["TEMP"], text_color="#00ff00")
        self.val_ambient.configure(text=data["AMBIENT"], text_color="#ffaa00") 
        
        self.lbl_facility.configure(text=f"SHELF LIFE ({self.facility_temp}°C):")
        self.val_facility.configure(text=data[facility_key], text_color="#00aaff") 
        
        action_color = "#00ff00"
        if "ship" in data["ACTION"].lower() or "cull" in data["ACTION"].lower() or "discard" in data["ACTION"].lower():
            action_color = "#ff0000"
        self.val_action.configure(text=data["ACTION"], text_color=action_color)

        self.result_container.place(relx=0, rely=0, relwidth=1, relheight=1)

    def reset_to_scanner(self):
        self.result_container.place_forget()
        self.scan_state = 0
        self.frames_captured = []
        self.scan_progress.set(0)
        self.scan_btn.configure(text="INITIATE CAPTURE [1/4]", state="normal")
        self.status_badge.configure(text="[ SYSTEM ONLINE ]", text_color="#00ff00")
        
        self.scanner_container.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.init_camera()

if __name__ == "__main__":
    app = AgritechQAApp()
    app.mainloop()
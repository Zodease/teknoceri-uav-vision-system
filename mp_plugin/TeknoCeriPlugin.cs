// TeknoCeri - Mission Planner Ozel Eklentisi (C# Plugin)
// Kurulum: Bu dosyayi dogrudan "C:\Program Files (x86)\Mission Planner\plugins\" klasorune kopyalayin.
// Mission Planner acilista .cs eklentisini otomatik derler ve FlightData sag tik menusune ekler.

using System;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using MissionPlanner;
using MissionPlanner.Plugin;
using MissionPlanner.Utilities;

namespace TeknoCeriPlugin
{
    public class TeknoCeriIHAPlugin : Plugin
    {
        private const int RedPayloadChannel = 9;    // Mavi hedef (4x4 m) -> Kirmizi yuk
        private const int BluePayloadChannel = 10;  // Kirmizi hedef (2x2 m) -> Mavi yuk
        private const int PwmLocked = 1100;
        private const int PwmRelease = 1900;

        private string _videoUrl = "http://raspberrypi.local:8080/video";
        private Form _panelForm;
        private Label _lblTelem;
        private TextBox _txtVideoUrl;

        public override string Name => "TeknoCeri Sabit Kanat IHA Eklentisi";
        public override string Version => "1.0.0";
        public override string Author => "TeknoCeri IHA Takimi";

        public override bool Init()
        {
            loopratehz = 2.0f; // Saniyede 2 kez telemetri guncelle
            return true;
        }

        public override bool Loaded()
        {
            var menuItem = new ToolStripMenuItem("TeknoCeri Gorev 2 & Kamera Paneli");
            menuItem.Click += (s, e) => OpenTeknoCeriPanel();
            Host.FDMenuMap.Items.Add(menuItem);
            return true;
        }

        public override bool Loop()
        {
            if (_panelForm != null && !_panelForm.IsDisposed && _lblTelem != null)
            {
                string summary = string.Format(
                    "Mod: {0} | Irtifa: {1:0.1} m | Yer Hizi: {2:0.1} m/s | Roll: {3:+0.0;-0.0} | Pitch: {4:+0.0;-0.0}",
                    Host.cs.mode, Host.cs.alt, Host.cs.groundspeed, Host.cs.roll, Host.cs.pitch
                );
                try
                {
                    _panelForm.BeginInvoke((Action)(() => _lblTelem.Text = summary));
                }
                catch { }
            }
            return true;
        }

        public override bool Exit()
        {
            if (_panelForm != null && !_panelForm.IsDisposed)
                _panelForm.Close();
            return true;
        }

        private void OpenTeknoCeriPanel()
        {
            if (_panelForm != null && !_panelForm.IsDisposed)
            {
                _panelForm.BringToFront();
                return;
            }

            _panelForm = new Form
            {
                Text = "TeknoCeri - Gorev 2 & Canli Kamera Kontrolu",
                Size = new Size(470, 290),
                BackColor = Color.FromArgb(20, 24, 32),
                ForeColor = Color.WhiteSmoke,
                StartPosition = FormStartPosition.CenterScreen,
                FormBorderStyle = FormBorderStyle.FixedToolWindow
            };

            _lblTelem = new Label
            {
                Text = "Telemetri bekleniyor...",
                Location = new Point(16, 16),
                Size = new Size(430, 24),
                ForeColor = Color.LightGreen
            };

            var lblUrl = new Label
            {
                Text = "Raspberry Pi MJPEG / Video URL:",
                Location = new Point(16, 52),
                Size = new Size(240, 20)
            };

            _txtVideoUrl = new TextBox
            {
                Text = _videoUrl,
                Location = new Point(16, 76),
                Size = new Size(310, 24),
                BackColor = Color.FromArgb(32, 38, 50),
                ForeColor = Color.White
            };

            var btnOpenCam = new Button
            {
                Text = "Kamerayi Ac",
                Location = new Point(334, 75),
                Size = new Size(105, 26),
                BackColor = Color.FromArgb(59, 130, 246),
                FlatStyle = FlatStyle.Flat
            };
            btnOpenCam.Click += (s, e) =>
            {
                _videoUrl = _txtVideoUrl.Text.Trim();
                // Tarayicida ac + HUD MJPEG kaynagi icin kullaniciya bilgi ver
                try
                {
                    Process.Start(new ProcessStartInfo(_videoUrl.Replace("/video", "/")) { UseShellExecute = true });
                }
                catch (Exception ex)
                {
                    MessageBox.Show("Video URL acilamadi: " + ex.Message);
                }
            };

            var btnDropRed = new Button
            {
                Text = "Yuk 1 Birak (Kirmizi Yuk - Ch 9)",
                Location = new Point(16, 125),
                Size = new Size(205, 38),
                BackColor = Color.FromArgb(220, 38, 38),
                FlatStyle = FlatStyle.Flat
            };
            btnDropRed.Click += (s, e) => SendServo(RedPayloadChannel, PwmRelease);

            var btnDropBlue = new Button
            {
                Text = "Yuk 2 Birak (Mavi Yuk - Ch 10)",
                Location = new Point(234, 125),
                Size = new Size(205, 38),
                BackColor = Color.FromArgb(37, 99, 235),
                FlatStyle = FlatStyle.Flat
            };
            btnDropBlue.Click += (s, e) => SendServo(BluePayloadChannel, PwmRelease);

            var btnLock = new Button
            {
                Text = "Tum Yuk Servolarini Kilitle (Reset - 1100 us)",
                Location = new Point(16, 178),
                Size = new Size(423, 34),
                BackColor = Color.FromArgb(55, 65, 81),
                FlatStyle = FlatStyle.Flat
            };
            btnLock.Click += (s, e) =>
            {
                SendServo(RedPayloadChannel, PwmLocked);
                SendServo(BluePayloadChannel, PwmLocked);
            };

            _panelForm.Controls.AddRange(new Control[]
            {
                _lblTelem, lblUrl, _txtVideoUrl, btnOpenCam, btnDropRed, btnDropBlue, btnLock
            });
            _panelForm.Show();
        }

        private void SendServo(int channel, int pwm)
        {
            try
            {
                MainV2.comPort.doCommand(
                    (byte)MainV2.comPort.sysidcurrent,
                    (byte)MainV2.comPort.compidcurrent,
                    MAVLink.MAV_CMD.DO_SET_SERVO,
                    channel, pwm, 0, 0, 0, 0, 0
                );
            }
            catch (Exception ex)
            {
                MessageBox.Show("Servo komutu gonderilemedi: " + ex.Message);
            }
        }
    }
}

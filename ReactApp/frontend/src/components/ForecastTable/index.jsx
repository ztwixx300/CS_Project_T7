import { useState, useEffect } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { Button, Chip, CircularProgress, LinearProgress, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Box, Typography } from "@mui/material";
import { Chart as ChartJS, plugins } from "chart.js/auto";
import { Bar, Line } from "react-chartjs-2";

// ---- AQI bar: 0 to max, fill colored by category, current value marked under the end of the fill ----
function AQIBar({ date, aqi, category, color, max = 500 }) {
    const pct = Math.min(aqi / max, 1) * 100;   // fill stops at 100% if AQI goes past max

    return (
        <Box sx={{ width: '100%', maxWidth: 600, mx: 'auto', mt: 2, color: '#fff' }}>
            <Typography variant="h5" sx={{ fontWeight: 600, mb: 1 }}>
                {new Date(date + 'T00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })} {'-'} AQI - {category}
            </Typography>

            <LinearProgress
                variant="determinate"
                value={pct}
                sx={{
                    height: 24,
                    borderRadius: 1,
                    backgroundColor: '#fff',
                    '& .MuiLinearProgress-bar': { backgroundColor: color },
                }}
            />
          
            {/* labels under the bar: 0, current value at the end of the fill, max */}
            <Box sx={{ position: 'relative', height: 28, mt: 0.5 }}>
                {pct > 10 && (
                    <Typography variant="body2" sx={{ position: 'absolute', left: 0 }}>0</Typography>
                )}
                <Typography
                    variant="body2"
                    sx={{ position: 'absolute', left: `${pct}%`, transform: 'translateX(-50%)', fontWeight: 700 }}
                >
                    {aqi}
                </Typography>
                {pct < 90 && (
                    <Typography variant="body2" sx={{ position: 'absolute', right: 0 }}>{max}</Typography>
                )}
            </Box>
            <p>*Results are estimates*</p>
        </Box>
    );
}
function FcLineChart({days}) {
    const label = (d) =>
        new Date(d + 'T00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });

    const data = {
        labels: days.map((d) => label(d.date)),
        datasets: [
            {
                label: 'Forecast AQI',
                data: days.map((d) => d.aqi),
                borderColor: '#164d28',
                backgroundColor: '#28c21c',
                borderWidth: 5,
                pointRadius: 7,
                pointBorderColor: '#222',
                pointBorderWidth: 1.5,
            },
            {
                label: 'Last year actual AQI',
                data: days.map((d) => d.lastYearAQI),
                borderColor: '#165b86',
                backgroundColor: '#0da6de',
                borderWidth: 5,
                pointRadius: 7,
                pointBorderColor: '#222',
                pointBorderWidth: 1.5,
                spanGaps: true,

            }
        ],
    };

    const options = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            title: { display: true, text: 'Predicted Forecast Vs. Last Year', font: { size: 20, weight: 'bold' } },
            legend: { position: 'top', align: 'end', labels: { font: { weight: 'bold' } } },
            tooltip: { mode: 'index', intersect: false },

        },
        scales: {
            y: { beginAtZero: true, title: { display: true, text: 'AQI' }, ticks: { font: { weight: 'bold' } } },
            x: { ticks: { font: { weight: 'bold' } } },
        },
    };

    return (<Paper sx={{ mt: 4, p: 2, width: '100%', maxWidth: 1000, height: 450 }}>
        <Line data={data} options={options} />
    </Paper>
    )
}
function ForecastTable() {
    // zipcode comes from the URL: /forecast?zip=75201
    const [params] = useSearchParams();
    const zip = params.get('zip');

    const [phase, setPhase] = useState('idle')
    const [forecast, setForecast] = useState([])

    async function handlGenerate() {
        setPhase('loading')
        try {
            const response = await fetch(`/api/forecast?zip=${zip}`)
            if (!response.ok) {
                throw new Error(`Server responded with ${response.status}`)
            }
            const data = await response.json()
            setForecast(data.forecast)
            setPhase('done')
        } catch (error) {
            console.error(error)
            setPhase('error')
        }
    }

    // load the forecast when the page opens (and again if the zipcode changes)
    useEffect(() => {
        if (zip) handlGenerate();
    }, [zip]);

    // someone opened /forecast directly without a zipcode
    if (!zip) {
        return (
            <div className="fcTable">
                <p>Enter a zipcode first. <Link to="/">Go back</Link></p>
            </div>
        );
    }

    const sorted = [...forecast].sort((a, b) => a.date.localeCompare(b.date));
    const today = sorted[0];

    const chartData = {
        labels: sorted.map((d) => d.date),
        datasets: [
            {
                label: "AQI",
                data: sorted.map((d) => d.aqi),
                backgroundColor: sorted.map((d) => d.color),
                borderColor: '#333',
                borderWidth: 1,
            },
        ]
    };

    const chartOptions = {
        responsive: true,
        plugins: {
            legend: { display: false },
            title: { display: true, text: "7-day AQI forecast" }
        },
        scales: {
            y: { beginAtZero: true, title: { display: true, text: "AQI Value" } }
        },
    };

    const isLoading = phase === 'loading'

    return (
        <div className="fcTable">
            <div className='zipcode'>
                <h2>Air quality forecast for DFW</h2>
                <p>Showing zipcode {zip}. <Link to="/">Change zipcode</Link></p>
                {isLoading && <CircularProgress sx={{ color: '#4fd1c5' }} />}
                {today && <AQIBar date={today.date} aqi={today.aqi} category={today.category} color={today.color} />}
            </div>

            {phase === 'error' && (
                <p className="splash-status">
                    Could not load the forecast.{' '}
                    <Button onClick={handlGenerate} sx={{ color: '#4fd1c5' }}>Try again</Button>
                </p>
            )}

            {phase === 'done' && (
                <TableContainer component={Paper} sx={{ mt: 4, maxWidth: 700 }}>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableCell>Date</TableCell>
                                <TableCell align="center">AQI</TableCell>
                                <TableCell>Category</TableCell>
                                <TableCell align="right">PM2.5</TableCell>
                                <TableCell align="right">Ozone</TableCell>
                                <TableCell align="right">PM10</TableCell>
                                <TableCell align="right">NO2</TableCell>
                                <TableCell align="right">CO</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {sorted.map((day) => (
                                <TableRow key={day.date}>
                                    <TableCell>{day.date}</TableCell>
                                    <TableCell align="center">
                                        <Chip
                                            label={day.aqi}
                                            sx={{
                                                backgroundColor: day.color,
                                                color: ['#8F3F97', '#7E0023'].includes(day.color) ? '#fff' : '#000',
                                                fontWeight: 600,
                                                minWidth: 56,
                                            }}
                                        />
                                    </TableCell>
                                    <TableCell>{day.category}</TableCell>
                                    <TableCell align="right">{day.pm25}</TableCell>
                                    <TableCell align="right">{day.ozone ?? '-'}</TableCell>
                                    <TableCell align="right">{day.pm10 ?? '-'}</TableCell>
                                    <TableCell align="right">{day.no2 ?? '-'}</TableCell>
                                    <TableCell align="right">{day.co ?? '-'}</TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                </TableContainer>
            )}

            {phase === 'done' && (
                <Paper sx={{ mt: 4, p: 2, width: '100%', maxWidth: 700, height: 400 }}>
                    <Bar data={chartData} options={chartOptions} />
                </Paper>
            )}
            {phase === 'done' && <FcLineChart days={sorted} />} {  }
        </div>
    );
}
export default ForecastTable
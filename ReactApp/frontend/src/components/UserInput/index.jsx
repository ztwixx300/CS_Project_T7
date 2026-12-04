import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, TextField, Box } from '@mui/material';


export default function ZipEntry() {
    const [zip, setZip] = useState(''); 
    const navigate = useNavigate();
    const valid = /^\d{5}$/.test(zip);

    function handleGo() {
        if (valid) navigate(`/forecast?zip=${zip}`);
    }

    return (
        <div className="fcTable">
            <div className="zipcode">
                <h2>Air quality forecast for DFW</h2>
                <p>Enter a zipcode for an area in DFW you are interested in</p>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, justifyContent: 'center' }}>
                    <TextField
                        label="zipcode" variant="outlined" value={zip}
                        onChange={(e) => setZip(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleGo()}
                        sx={{ backgroundColor: '#fff', borderRadius: 1, width: 300 }}
                    />
                    <Button size="large" disabled={!valid} onClick={handleGo} sx={{
                        backgroundColor: '#4fd1c5', color: '#0f2027', fontWeight: 500,
                        borderRadius: '999px', px: 4, flexShrink: 0,
                        '&:hover': { backgroundColor: '#81e6d9' },
                    }}>Go</Button>
                </Box>
                
            </div>
        </div>    
    );
}